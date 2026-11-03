"""Dedicated passive interface receiver; graph/schema work follows the sample window."""
import argparse
import json
from pathlib import Path
import re
import time

import rclpy
from rcl_interfaces.srv import GetParameters
from rclpy.qos import qos_profile_sensor_data, QoSProfile, DurabilityPolicy, ReliabilityPolicy
from rclpy.serialization import serialize_message
from rosidl_runtime_py.convert import message_to_ordereddict
from rosidl_runtime_py.utilities import get_message, get_service
from timestamp_trace import TraceWriter


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seconds', type=int, required=True)
    args = parser.parse_args()
    rclpy.init()
    node = rclpy.create_node('driveguard_p104_dedicated_receiver')
    observed = {}
    subscriptions = []
    trace = TraceWriter(args.output.parent / 'p104-timestamps.jsonl', 'p104_dedicated')
    topics = {
        '/driveguard/ground_truth': 'std_msgs/msg/String',
        '/diagnostics': 'diagnostic_msgs/msg/DiagnosticArray',
        '/tf_static': 'tf2_msgs/msg/TFMessage',
        '/tf': 'tf2_msgs/msg/TFMessage',
        '/clock': 'rosgraph_msgs/msg/Clock',
        '/sensing/imu/tamagawa/imu_raw': 'sensor_msgs/msg/Imu',
        '/sensing/imu/imu_data': 'sensor_msgs/msg/Imu',
        '/sensing/vehicle_velocity_converter/twist_with_covariance': 'geometry_msgs/msg/TwistWithCovarianceStamped',
        '/sensing/gnss/pose': 'geometry_msgs/msg/PoseStamped',
        '/sensing/gnss/pose_with_covariance': 'geometry_msgs/msg/PoseWithCovarianceStamped',
        '/sensing/camera/traffic_light/camera_info': 'sensor_msgs/msg/CameraInfo',
        '/vehicle/status/velocity_status': 'autoware_vehicle_msgs/msg/VelocityReport',
        '/vehicle/status/steering_status': 'autoware_vehicle_msgs/msg/SteeringReport',
    }

    collecting = True
    state_constants = {}

    def receive(topic, msg):
        if not collecting:
            return
        now = time.monotonic()
        if hasattr(msg, 'point_step') and hasattr(msg, 'data'):
            sample = {'header': message_to_ordereddict(msg.header), 'width': msg.width, 'height': msg.height,
                      'point_step': msg.point_step, 'row_step': msg.row_step, 'data_bytes': len(msg.data),
                      'fields': [message_to_ordereddict(f) for f in msg.fields]}
        elif topic == '/diagnostics':
            sample = {'status': [message_to_ordereddict(s) for s in msg.status
                                 if any(key in s.name.lower() for key in ('ndt', 'pose_initializer', 'pointcloud_map'))]}
        else:
            sample = message_to_ordereddict(msg)
        value = observed.setdefault(topic, {'count': 0, 'first_monotonic': now, 'max_gap_seconds': 0,
                                            'sample': sample, 'backward_stamps': 0})
        if value['count']:
            value['max_gap_seconds'] = max(value['max_gap_seconds'], now - value['last_monotonic'])
        value['count'] += 1
        value['last_sample'] = sample
        if topic == '/diagnostics':
            status = value.setdefault('retained_status', {})
            for diagnostic in sample['status']:
                status[diagnostic['name']] = diagnostic
        if topic in ('/tf', '/tf_static'):
            edges = value.setdefault('edges', {})
            for transform in value['last_sample']['transforms']:
                key = transform['header']['frame_id'] + ' -> ' + transform['child_frame_id']
                edges[key] = transform
        value['last_monotonic'] = now
        stamp = msg.clock if topic == '/clock' else getattr(getattr(msg, 'header', None), 'stamp', None)
        if stamp is not None:
            ns = stamp.sec * 1000000000 + stamp.nanosec
            if topic in ('/clock', '/sensing/imu/tamagawa/imu_raw'):
                trace.record(topic, ns, getattr(getattr(msg, 'header', None), 'frame_id', ''), serialize_message(msg), now)
            value.setdefault('first_stamp_ns', ns)
            value['backward_stamps'] += int(ns < value.get('last_stamp_ns', ns))
            value['last_stamp_ns'] = ns

    def subscribe(topic, type_name):
        message_type = get_message(type_name)
        qos = (QoSProfile(depth=100, reliability=ReliabilityPolicy.RELIABLE,
                          durability=DurabilityPolicy.TRANSIENT_LOCAL) if topic == '/tf_static' else qos_profile_sensor_data)
        if topic.startswith('/api/') and any(e.qos_profile.durability == DurabilityPolicy.TRANSIENT_LOCAL
                                              for e in node.get_publishers_info_by_topic(topic)):
            qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        subscriptions.append(node.create_subscription(message_type, topic,
            lambda msg, topic=topic: receive(topic, msg), qos))
        if topic.startswith('/api/'):
            state_constants[topic] = {name: getattr(message_type, name) for name in dir(message_type)
                                      if name.isupper() and isinstance(getattr(message_type, name), (int, str))}

    for topic, type_name in topics.items():
        subscribe(topic, type_name)
    started = time.monotonic()
    next_discovery = started
    while time.monotonic() - started < args.seconds:
        rclpy.spin_once(node, timeout_sec=0.005)
        if time.monotonic() >= next_discovery:
            for topic, types in node.get_topic_names_and_types():
                ndt_cloud = types == ['sensor_msgs/msg/PointCloud2'] and any(
                    'ndt_scan_matcher' in endpoint.node_name for endpoint in node.get_subscriptions_info_by_topic(topic))
                if topic not in topics and (topic.startswith(('/api/localization/', '/api/operation_mode/')) or ndt_cloud or
                                           topic in ('/localization/kinematic_state', '/localization/pose_estimator/pose',
                                                     '/localization/pose_estimator/monte_carlo_initial_pose_marker',
                                                     '/localization/pose_estimator/exe_time_ms', '/localization/pose_estimator/iteration_num')):
                    if len(types) == 1:
                        subscribe(topic, types[0])
                        topics[topic] = types[0]
            next_discovery = time.monotonic() + 2
    finished = time.monotonic()
    collecting = False
    trace.close()
    report = {'status': 'captured', 'sample_window': [started, finished], 'topics': observed,
              'state_constants': state_constants,
              'schemas': {}, 'api_services': {}, 'use_sim_time': {}, 'errors': [],
              'scope': 'Passive samples and read-only parameter queries; no AD API commands; no ground-truth qualification'}

    critical = set()
    for topic in topics:
        for endpoint in node.get_publishers_info_by_topic(topic):
            name = endpoint.node_namespace.rstrip('/') + '/' + endpoint.node_name
            if name.startswith(('/sensing', '/localization')):
                critical.add(name)
    candidates = sorted(ns.rstrip('/') + '/' + name for name, ns in node.get_node_names_and_namespaces()
                        if ns.startswith(('/localization', '/planning')))
    names = sorted(critical) + [name for name in candidates if name not in critical]
    available_services = {name for name, _ in node.get_service_names_and_types()}
    names = [name for name in names if name + '/get_parameters' in available_services]
    report['parameter_query_started'] = time.monotonic()
    pending = []
    for name in names[:12]:
        client = node.create_client(GetParameters, name + '/get_parameters')
        pending.append((name, client, client.call_async(GetParameters.Request(names=['use_sim_time']))))
    extra_pending = []
    parameter_targets = {
        '/localization/pose_estimator/ndt_scan_matcher': ['initial_pose_estimation.particles_num',
            'initial_pose_estimation.n_startup_trials', 'dynamic_map_loading.map_radius', 'ndt.resolution'],
        '/localization/util/pose_initializer': ['map_height_fitter.target'],
    }
    for name, keys in parameter_targets.items():
        if name + '/get_parameters' in available_services:
            client = node.create_client(GetParameters, name + '/get_parameters')
            extra_pending.append((name, keys, client, client.call_async(GetParameters.Request(names=keys))))
    deadline = time.monotonic() + 5
    while (any(not future.done() for _, _, future in pending) or
           any(not future.done() for _, _, _, future in extra_pending)) and time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.05)
    for name, client, future in pending:
        try:
            values = future.result().values if future.done() else []
            report['use_sim_time'][name] = values[0].bool_value if values and values[0].type == 1 else None
        except Exception as error:
            report['use_sim_time'][name] = {'error': str(error)}
        node.destroy_client(client)
    report['localization_parameters'] = {}
    for name, keys, client, future in extra_pending:
        try:
            report['localization_parameters'][name] = (dict(zip(keys, [message_to_ordereddict(v) for v in future.result().values]))
                                                       if future.done() else {'error': 'query timeout'})
        except Exception as error:
            report['localization_parameters'][name] = {'error': str(error)}
        node.destroy_client(client)

    report['parameter_query_finished'] = time.monotonic()
    for subscription in subscriptions:
        node.destroy_subscription(subscription)

    def schema(type_name):
        parts = type_name.split('/')
        canonical = '/'.join((parts[0], 'msg', parts[-1]))
        if canonical in report['schemas']:
            return
        cls = get_message(canonical)
        fields = cls.get_fields_and_field_types()
        report['schemas'][canonical] = {'fields': fields, 'constants': constants(cls)}
        for value in fields.values():
            for child in re.findall(r'\b[a-z]\w*/(?:msg/)?[A-Z]\w*', value):
                schema(child)

    def constants(cls):
        return {name: getattr(cls, name) for name in dir(cls) if name.isupper() and not name.startswith('_')
                and isinstance(getattr(cls, name), (int, float, str, bool))}

    for name, types in node.get_service_names_and_types():
        if not name.startswith('/api/'):
            continue
        for type_name in types:
            try:
                cls = get_service(type_name)
                data = {}
                for label, part in (('request', cls.Request), ('response', cls.Response)):
                    fields = part.get_fields_and_field_types()
                    data[label] = {'fields': fields, 'constants': constants(part)}
                    for value in fields.values():
                        for child in re.findall(r'\b[a-z]\w*/(?:msg/)?[A-Z]\w*', value):
                            schema(child)
                report['api_services'][name] = {'type': type_name, **data}
            except Exception as error:
                report['errors'].append({'service': name, 'error': str(error)})
    args.output.write_text(json.dumps(report, indent=2))
    print('P1-04 INTERFACE CAPTURE: ' + str(args.output), flush=True)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
