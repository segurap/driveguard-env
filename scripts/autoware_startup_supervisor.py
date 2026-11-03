"""Bounded, non-engaging Autoware startup observation inside the Linux container."""

import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import time

import rclpy
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import PointCloud2
from sensor_msgs.msg import Imu
from geometry_msgs.msg import TwistWithCovarianceStamped
from nav_msgs.msg import Odometry
from tf2_msgs.msg import TFMessage
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from rclpy.serialization import serialize_message
from timestamp_trace import TOPICS, TraceWriter
from background_sampler import BackgroundSampler
from process_exit_observer import parse_stat
from process_memory import collect_process_memory
from timing_window import assess_timing_window
from liveness_watchdog import StreamWatchdog


def process_table():
    result = {}
    for directory in Path('/proc').iterdir():
        if not directory.name.isdigit():
            continue
        try:
            fields = (directory / 'stat').read_text().rsplit(')', 1)[1].split()
            result[int(directory.name)] = (int(fields[1]), fields[19], fields[0])  # parent, start ticks, state
        except (OSError, IndexError):
            continue
    return result


def capture(command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=5)
        return {"returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"error": str(error)}


def interface_snapshot(node):
    """Read graph/QoS and installed service schemas; never call an AD API service."""
    from rosidl_runtime_py.utilities import get_service

    result = {'scope': 'After observation window; discovery/schema only, not service readiness or success',
              'started_monotonic': time.monotonic(), 'topics': {}, 'services': {}, 'errors': []}
    for name, types in node.get_topic_names_and_types():
        if name not in ('/clock', '/tf', '/tf_static') and not name.startswith(
                ('/sensing/', '/vehicle/', '/control/command/', '/driveguard/')):
            continue
        value = {'types': types}
        for direction, getter in (('publishers', node.get_publishers_info_by_topic),
                                  ('subscribers', node.get_subscriptions_info_by_topic)):
            try:
                value[direction] = [{
                    'node': endpoint.node_namespace.rstrip('/') + '/' + endpoint.node_name,
                    'type': endpoint.topic_type,
                    'qos': {field: str(getattr(endpoint.qos_profile, field))
                            for field in ('reliability', 'durability', 'history', 'depth',
                                          'deadline', 'lifespan', 'liveliness', 'liveliness_lease_duration')},
                } for endpoint in getter(name)]
            except Exception as error:
                result['errors'].append({'topic': name, 'direction': direction, 'error': str(error)})
        result['topics'][name] = value
    for name, types in node.get_service_names_and_types():
        if not name.startswith('/api/'):
            continue
        value = {'types': types, 'schemas': {}}
        for type_name in types:
            try:
                service = get_service(type_name)
                value['schemas'][type_name] = {
                    'request': service.Request.get_fields_and_field_types(),
                    'response': service.Response.get_fields_and_field_types(),
                }
            except Exception as error:
                result['errors'].append({'service': name, 'type': type_name, 'error': str(error)})
        result['services'][name] = value
    result['finished_monotonic'] = time.monotonic()
    result['status'] = 'captured_with_errors' if result['errors'] else 'captured'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True, type=Path)
    parser.add_argument('--seconds', required=True, type=int)
    args = parser.parse_args()
    if not 30 <= args.seconds <= 600:
        parser.error('--seconds must be 30..600')
    report_path = args.session / 'startup.json'
    stack_log = args.session / 'autoware-stack.log'
    report = {"status": "starting", "observation_seconds": args.seconds,
              "engage_requested": False, "route_requested": False,
              "scope": "Process graph and live-input startup observation; not driving/ML readiness or command acknowledgement",
              "resources": [], "fatal_log_markers": [], "owned_processes": {}}
    stopping = False
    process = None
    node = None
    owned = {}
    context_ready = False
    trace = TraceWriter(args.session / 'observer-timestamps.jsonl', 'observer_local')
    sampler = None

    def measure(name, function, *arguments, **keywords):
        """Bounded timing evidence; does not change callback or acceptance policy."""
        started = time.monotonic()
        try:
            return function(*arguments, **keywords)
        finally:
            finished = time.monotonic()
            timing = report.setdefault('observer_work', {})
            value = timing.setdefault(name, {'count': 0, 'max_seconds': 0, 'slowest_intervals': []})
            duration = finished - started
            value['count'] += 1
            value['max_seconds'] = max(value['max_seconds'], duration)
            if duration >= 0.05:
                intervals = value['slowest_intervals']
                intervals.append({'start_monotonic': started, 'end_monotonic': finished, 'seconds': duration})
                intervals.sort(key=lambda item: item['seconds'], reverse=True)
                del intervals[20:]

    def stop(*_):
        nonlocal stopping
        stopping = True

    def save():
        if sampler:
            value = sampler.poll()
            if value is not None:
                report['resources'].append(value)
            report['resource_sampling'] = sampler.status()
        trace.flush()
        report['timestamp_trace'] = trace.status()
        temporary = report_path.with_suffix('.tmp')
        temporary.write_text(json.dumps(report, indent=2), encoding='utf-8')
        temporary.replace(report_path)

    def remember_children():
        table = process_table()
        if process is None:
            return
        parents = {process.pid}
        visited = set(parents)
        if process.pid in table:
            if process.pid in owned and owned[process.pid] != table[process.pid][1]:
                return
            owned.setdefault(process.pid, table[process.pid][1])
        while parents:
            children = {pid for pid, (parent, _, _) in table.items() if parent in parents and pid not in visited}
            for pid in children:
                owned.setdefault(pid, table[pid][1])
            visited.update(children)
            parents = children
        report['owned_processes'] = {str(pid): ticks for pid, ticks in owned.items()}

    def alive_owned():
        table = process_table()
        return [pid for pid, ticks in owned.items()
                if pid in table and table[pid][1] == ticks and table[pid][2] != 'Z']

    def resource_sample():
        identities = dict(owned)
        identities[os.getpid()] = parse_stat(Path(f'/proc/{os.getpid()}/stat').read_text())['start_ticks']
        roles = {os.getpid(): 'startup_observer'}
        session_process_errors = []
        try:
            bridge_state = json.loads((args.session / 'bridge.json').read_text())
            worker_state = (bridge_state.get('camera_isolation') or {}).get('worker', {})
            for role, state in (('transport_bridge', bridge_state), ('camera_worker', worker_state)):
                if state.get('process_id') and state.get('start_ticks'):
                    identities[state['process_id']] = state['start_ticks']
                    roles[state['process_id']] = role
        except (OSError, ValueError) as error:
            session_process_errors.append(str(error))
        return {
            "monotonic": time.monotonic(),
            "memory": Path('/proc/meminfo').read_text(),
            "cgroup_memory_events": Path('/sys/fs/cgroup/memory.events').read_text()
            if Path('/sys/fs/cgroup/memory.events').exists() else None,
            'process_memory': collect_process_memory(identities, roles),
            'session_process_memory_errors': session_process_errors,
            "gpu": capture(['nvidia-smi', '--query-gpu=memory.used,memory.free,memory.total,utilization.gpu',
                            '--format=csv,noheader,nounits']),
        }

    sampler = BackgroundSampler(resource_sample)

    try:
        rclpy.init()
        context_ready = True
        signal.signal(signal.SIGINT, stop)
        signal.signal(signal.SIGTERM, stop)
        node = rclpy.create_node('driveguard_autoware_startup_observer')
        samples = {'/clock': {'count': 0}, '/sensing/lidar/top/pointcloud_raw': {'count': 0}}
        health_samples = {}
        readiness_window = None
        readiness_candidate = None
        readiness_stable_snapshots = 0
        transforms = {'/tf': {}, '/tf_static': {}}
        clock_resets = 0
        clock_watchdog = StreamWatchdog('/clock', 5.0)

        def stamp_ns(stamp):
            return stamp.sec * 1000000000 + stamp.nanosec

        def receive_header(topic, message):
            now = time.monotonic()
            if topic in TOPICS:
                trace.record(topic, stamp_ns(message.header.stamp), message.header.frame_id,
                             serialize_message(message), now)
            value = health_samples.setdefault(topic, {'count': 0, 'max_receive_gap_seconds': 0,
                                                       'header_regressions': 0})
            if value['count']:
                value['max_receive_gap_seconds'] = max(value['max_receive_gap_seconds'],
                                                       now - value['last_received_monotonic'])
            stamp = stamp_ns(message.header.stamp)
            if stamp < value.get('last_header_stamp_ns', stamp):
                value['header_regressions'] += 1
            value.update(count=value['count'] + 1, last_received_monotonic=now,
                         frame_id=message.header.frame_id, last_header_stamp_ns=stamp,
                         first_header_stamp_ns=value.get('first_header_stamp_ns', stamp),
                         minimum_header_stamp_ns=min(value.get('minimum_header_stamp_ns', stamp), stamp),
                         negative_header_stamp_count=value.get('negative_header_stamp_count', 0) + (stamp < 0))
            if readiness_window is not None:
                window_value = readiness_window['samples'].setdefault(
                    topic, {'count': 0, 'max_receive_gap_seconds': 0,
                            'header_regressions': 0, 'negative_header_stamp_count': 0})
                previous = window_value.get('last_received_monotonic')
                if previous is not None:
                    window_value['max_receive_gap_seconds'] = max(
                        window_value['max_receive_gap_seconds'], now - previous)
                previous_stamp = window_value.get('last_header_stamp_ns')
                if previous_stamp is not None and stamp < previous_stamp:
                    window_value['header_regressions'] += 1
                window_value.update(count=window_value['count'] + 1,
                                    last_received_monotonic=now, last_header_stamp_ns=stamp)
                window_value['negative_header_stamp_count'] += stamp < 0

        def receive_tf(topic, message):
            for transform in message.transforms:
                parent = transform.header.frame_id.lstrip('/')
                child = transform.child_frame_id.lstrip('/')
                transforms[topic][(parent, child)] = {
                    'parent': parent, 'child': child,
                    'stamp_ns': stamp_ns(transform.header.stamp),
                    'last_received_monotonic': time.monotonic(),
                    'translation': {axis: getattr(transform.transform.translation, axis) for axis in ('x', 'y', 'z')},
                    'rotation': {axis: getattr(transform.transform.rotation, axis) for axis in ('x', 'y', 'z', 'w')},
                }

        def health_snapshot():
            now = time.monotonic()
            clock = samples['/clock'].get('last_clock_ns')
            edges = [edge for group in transforms.values() for edge in group.values()]
            graph = {}
            for edge in edges:
                graph.setdefault(edge['parent'], set()).add(edge['child'])
                graph.setdefault(edge['child'], set()).add(edge['parent'])

            def path_to(frame):
                pending = [('base_link', ['base_link'])]
                visited = {'base_link'}
                for current, path in pending:
                    if current == frame:
                        return path
                    for neighbor in sorted(graph.get(current, set()) - visited):
                        visited.add(neighbor)
                        pending.append((neighbor, path + [neighbor]))
                return None

            values = {}
            for topic, value in health_samples.items():
                values[topic] = dict(value,
                    receive_silence_seconds=now - value['last_received_monotonic'],
                    header_age_vs_latest_clock_seconds=(clock - value['last_header_stamp_ns']) / 1e9
                    if clock is not None else None,
                    base_link_frame_path=path_to(value['frame_id'].lstrip('/')))
            report['sensor_health'] = {
                'status': 'evidence_only', 'observed_monotonic': now,
                'scope': 'Passive callback timing and received TF graph; not a tf2 lookup, calibrated latency or health qualification',
                'clock_regressions': clock_resets,
                'clock_receive_silence_seconds': now - samples['/clock']['last_received_monotonic']
                if samples['/clock']['count'] else None,
                'samples': values,
                'transforms': {topic: list(group.values()) for topic, group in transforms.items()},
                'expected_topics': ['/sensing/imu/tamagawa/imu_raw', '/sensing/imu/imu_data',
                                    '/sensing/vehicle_velocity_converter/twist_with_covariance'],
                'map_to_base_link_frame_path': None,
            }
            # Connectivity is reported even before localization, without asserting time validity.
            map_path = path_to('map')
            report['sensor_health']['map_to_base_link_frame_path'] = list(reversed(map_path)) if map_path else None
            report['sensor_health']['missing_topics'] = [topic for topic in report['sensor_health']['expected_topics']
                                                        if topic not in values]
            if readiness_window is not None:
                readiness_window['duration_seconds'] = now - readiness_window['started_monotonic']
                readiness_window['clock_regressions'] = clock_resets - readiness_window['clock_regressions_at_start']
                readiness_window['verdict'] = assess_timing_window(readiness_window)
                report['readiness_timing_window'] = readiness_window

        def receive(topic, message):
            nonlocal clock_resets
            received = time.monotonic()
            if topic == '/clock':
                trace.record(topic, stamp_ns(message.clock), '', serialize_message(message), received)
            value = samples[topic]
            value['count'] += 1
            value['last_received_monotonic'] = received
            if topic == '/clock':
                clock = stamp_ns(message.clock)
                if clock < value.get('last_clock_ns', clock):
                    clock_resets += 1
                value['last_clock_ns'] = clock
                value.setdefault('first_clock_ns', value['last_clock_ns'])
            else:
                value['last_data_bytes'] = len(message.data)

        subscriptions = []
        filtered_cloud = {'count': 0, 'valid_nonempty_count': 0, 'invalid_layout_count': 0,
                          'scope': 'Passive ring-filter output metadata; no point data rewritten'}

        def receive_filtered(message):
            filtered_cloud['count'] += 1
            filtered_cloud.update(width=message.width, height=message.height, point_step=message.point_step,
                                  row_step=message.row_step, data_bytes=len(message.data),
                                  frame_id=message.header.frame_id, last_received_monotonic=time.monotonic())
            if (message.point_step <= 0 or message.height <= 0
                    or message.row_step < message.width * message.point_step
                    or len(message.data) != message.row_step * message.height):
                filtered_cloud['invalid_layout_count'] += 1
            elif message.width > 0 and len(message.data) > 0:
                filtered_cloud['valid_nonempty_count'] += 1

        if os.environ.get('DRIVEGUARD_POINTCLOUD_OVERLAY'):
            subscriptions.append(node.create_subscription(
                PointCloud2, '/sensing/lidar/top/pointcloud_before_sync', receive_filtered, qos_profile_sensor_data))
            report['filtered_cloud'] = filtered_cloud
        for topic, msg_type in (('/clock', Clock), ('/sensing/lidar/top/pointcloud_raw', PointCloud2)):
            subscriptions.append(node.create_subscription(
                msg_type, topic, lambda msg, name=topic: receive(name, msg), qos_profile_sensor_data))
        for topic, msg_type in (('/sensing/imu/tamagawa/imu_raw', Imu),
                                ('/sensing/imu/imu_data', Imu),
                                ('/sensing/vehicle_velocity_converter/twist_with_covariance', TwistWithCovarianceStamped),
                                ('/localization/kinematic_state', Odometry)):
            subscriptions.append(node.create_subscription(
                msg_type, topic, lambda msg, name=topic: receive_header(name, msg), qos_profile_sensor_data))
        static_qos = QoSProfile(depth=100, reliability=ReliabilityPolicy.RELIABLE,
                                durability=DurabilityPolicy.TRANSIENT_LOCAL)
        for topic, qos in (('/tf', qos_profile_sensor_data), ('/tf_static', static_qos)):
            subscriptions.append(node.create_subscription(
                TFMessage, topic, lambda msg, name=topic: receive_tf(name, msg), qos))
        discovery_until = time.monotonic() + 2
        while time.monotonic() < discovery_until:
            rclpy.spin_once(node, timeout_sec=0.2)
        report['baseline_nodes'] = node.get_node_names_and_namespaces()
        baseline_names = {namespace.rstrip('/') + '/' + name for name, namespace in report['baseline_nodes']}
        groups = ('localization', 'perception', 'planning', 'control')
        if any(name.startswith('/' + group + '/') for name in baseline_names for group in groups):
            raise RuntimeError('Autoware namespace nodes already exist in domain 43; refusing a mixed session')
        sampler.request()
        with stack_log.open('w', encoding='utf-8') as output:
            environment = os.environ.copy()
            environment['DRIVEGUARD_SESSION_DIR'] = str(args.session)
            process = subprocess.Popen(['bash', str(args.session / 'autoware.sh')], stdout=output,
                                       stderr=subprocess.STDOUT, start_new_session=True, env=environment)
            report['launch_pid'] = process.pid
            report['status'] = 'observing'
            save()
            deadline = time.monotonic() + args.seconds
            next_sample = 0
            next_tree_check = 0
            with stack_log.open(encoding='utf-8', errors='replace') as reader:
                while not stopping and time.monotonic() < deadline:
                    measure('spin_once', rclpy.spin_once, node, timeout_sec=0.2)
                    watchdog_failure = clock_watchdog.observe(samples['/clock']['count'], time.monotonic())
                    report['liveness_watchdog'] = {
                        'status': 'failed' if watchdog_failure else 'watching',
                        'stream': '/clock', 'count': samples['/clock']['count'],
                        'maximum_silence_seconds': 5.0,
                        'last_change_monotonic': clock_watchdog.last_change_monotonic,
                        'failure': watchdog_failure,
                    }
                    if watchdog_failure:
                        save()
                        raise RuntimeError('liveness watchdog: /clock stopped advancing for '
                                           + f"{watchdog_failure['silence_seconds']:.3f} seconds")
                    resource = sampler.poll()
                    if resource is not None:
                        report['resources'].append(resource)
                    if time.monotonic() >= next_tree_check:
                        measure('process_tree', remember_children)
                        next_tree_check = time.monotonic() + 1
                    raw_chunk = measure('stack_log_read', reader.read, 65536)
                    chunk = raw_chunk.lower()
                    if raw_chunk.strip():
                        report['last_stack_lines'] = [line[:240] for line in raw_chunk.splitlines()[-3:]]
                    for marker in ('process has died', 'out of memory', 'bad_alloc', 'cuda error',
                                   'failed to load component', 'failed to load node',
                                   'component constructor threw an exception', 'terminate called after throwing'):
                        if marker in chunk and marker not in report['fatal_log_markers']:
                            report['fatal_log_markers'].append(marker)
                    if process.poll() is not None:
                        raise RuntimeError('Autoware launcher exited early: ' + str(process.returncode))
                    if time.monotonic() >= next_sample:
                        graph_nodes = measure('node_graph', node.get_node_names_and_namespaces)
                        full_names = sorted(namespace.rstrip('/') + '/' + name for name, namespace in graph_nodes)
                        report['nodes'] = full_names
                        report['new_nodes'] = [name for name in full_names if name not in baseline_names]
                        report['services'] = measure('service_graph', node.get_service_names_and_types)
                        report['input_samples'] = samples
                        criteria = {
                            'namespace_groups': all(any(name.startswith('/' + group + '/') for name in full_names)
                                                    for group in groups),
                            'localization_samples': health_samples.get('/localization/kinematic_state', {}).get('count', 0) >= 3,
                            'required_sensor_samples': all(health_samples.get(topic, {}).get('count', 0) >= 3 for topic in (
                                '/sensing/imu/tamagawa/imu_raw', '/sensing/imu/imu_data',
                                '/sensing/vehicle_velocity_converter/twist_with_covariance')),
                            'clock_and_lidar': all(samples[topic]['count'] >= 3 for topic in samples),
                        }
                        signature = tuple(full_names)
                        if all(criteria.values()):
                            if signature == readiness_candidate:
                                readiness_stable_snapshots += 1
                            else:
                                readiness_candidate = signature
                                readiness_stable_snapshots = 1
                        else:
                            readiness_candidate = None
                            readiness_stable_snapshots = 0
                        if readiness_window is None and readiness_stable_snapshots >= 3:
                            started = time.monotonic()
                            readiness_window = {
                                'status': 'measuring', 'started_monotonic': started,
                                'activation_criteria': criteria, 'stable_graph_snapshots': readiness_stable_snapshots,
                                'graph_node_count': len(full_names), 'bound_seconds': 0.5,
                                'minimum_seconds': 60.0,
                                'expected_topics': ['/sensing/imu/tamagawa/imu_raw', '/sensing/imu/imu_data',
                                                    '/sensing/vehicle_velocity_converter/twist_with_covariance',
                                                    '/localization/kinematic_state'],
                                'samples': {}, 'clock_regressions_at_start': clock_resets,
                                'clock_regressions': 0, 'duration_seconds': 0.0,
                            }
                            report['readiness_timing_window'] = readiness_window
                            print('READINESS TIMING: window started after 3 stable graph snapshots; nodes='
                                  + str(len(full_names)), flush=True)
                        sampler.request()
                        measure('health_snapshot', health_snapshot)
                        measure('report_write', save)
                        print('AUTOWARE OBSERVATION: nodes=' + str(len(full_names)) + ' clock='
                              + str(samples['/clock']['count']) + ' lidar='
                              + str(samples['/sensing/lidar/top/pointcloud_raw']['count']), flush=True)
                        latest_resource = report['resources'][-1] if report['resources'] else {}
                        gpu = latest_resource.get('gpu', {'error': latest_resource.get('error', 'sample pending')})
                        print('GPU memory used/free/total MiB, utilization %: '
                              + gpu.get('stdout', gpu.get('error', 'unavailable')).strip(), flush=True)
                        for topic, value in report['sensor_health']['samples'].items():
                            print('SENSOR HEALTH: ' + topic + ' count=' + str(value['count'])
                                  + ' frame=' + value['frame_id'] + ' age_vs_clock_s='
                                  + str(round(value['header_age_vs_latest_clock_seconds'], 3)
                                        if value['header_age_vs_latest_clock_seconds'] is not None else None)
                                  + ' TF_path=' + str(value['base_link_frame_path']), flush=True)
                        for line in report.get('last_stack_lines', []):
                            print('AUTOWARE LOG: ' + line, flush=True)
                        next_sample = time.monotonic() + 10
                    if report['fatal_log_markers']:
                        raise RuntimeError('Autoware startup errors: ' + ', '.join(report['fatal_log_markers']))
        now = time.monotonic()
        names = report.get('new_nodes', [])
        report['namespace_groups'] = {group: any(name.startswith('/' + group + '/') for name in names)
                                      for group in groups}
        report['input_samples'] = samples
        if readiness_window is not None:
            readiness_window['status'] = 'complete'
        health_snapshot()
        fresh = all(value['count'] >= 3 and now - value.get('last_received_monotonic', 0) <= 5
                    for value in samples.values())
        advancing = samples['/clock'].get('last_clock_ns', 0) > samples['/clock'].get('first_clock_ns', 0)
        passed = (not stopping and len(names) >= 10 and all(report['namespace_groups'].values())
                  and fresh and advancing and samples['/sensing/lidar/top/pointcloud_raw'].get('last_data_bytes', 0) > 0)
        report['status'] = 'startup_observed' if passed else 'incomplete'
        if not stopping:
            # Expensive graph/schema discovery is deliberately outside the timed window.
            report['runtime_interfaces'] = interface_snapshot(node)
            if os.environ.get('DRIVEGUARD_POINTCLOUD_OVERLAY'):
                expected = Path(os.environ['DRIVEGUARD_POINTCLOUD_OVERLAY']) / 'autoware_pointcloud_preprocessor/lib'
                loaded = set()
                for pid in owned:
                    try:
                        for line in Path(f'/proc/{pid}/maps').read_text().splitlines():
                            if 'libpointcloud_preprocessor_filter.so' in line:
                                loaded.add(line.split()[-1])
                    except OSError:
                        continue
                report['pointcloud_loaded_libraries'] = sorted(loaded)
                report['pointcloud_overlay_verified'] = (
                    str(expected / 'libpointcloud_preprocessor_filter.so') in loaded
                    and filtered_cloud['valid_nonempty_count'] >= 3 and filtered_cloud['invalid_layout_count'] == 0)
                if not report['pointcloud_overlay_verified']:
                    report['status'] = 'pointcloud_overlay_unqualified'
                    passed = False
            print('INTERFACE CAPTURE: ' + report['runtime_interfaces']['status'] + ' topics='
                  + str(len(report['runtime_interfaces']['topics'])) + ' AD API services='
                  + str(len(report['runtime_interfaces']['services'])), flush=True)
        return 0 if passed else 1
    except Exception as error:
        report.update(status='failed', error=str(error))
        print('AUTOWARE STARTUP FAILED: ' + str(error), flush=True)
        return 1
    finally:
        if sampler:
            state = sampler.close(timeout=6)
            if state['thread_alive']:
                report['status'] = 'resource_sampling_cleanup_incomplete'
        trace.close()
        remember_children()
        # Only signal recorded descendants whose /proc start ticks still match (avoid PID reuse).
        for sig, grace in ((signal.SIGINT, 10), (signal.SIGTERM, 5), (signal.SIGKILL, 3)):
            for pid in alive_owned():
                try:
                    os.kill(pid, sig)
                except ProcessLookupError:
                    pass
            until = time.monotonic() + grace
            while alive_owned() and time.monotonic() < until:
                if process:
                    process.poll()
                time.sleep(0.2)
        report['remaining_owned_pids'] = alive_owned()
        table = process_table()
        report['zombie_owned_pids'] = [pid for pid, ticks in owned.items()
                                      if pid in table and table[pid][1] == ticks and table[pid][2] == 'Z']
        if report['remaining_owned_pids']:
            report['status'] = 'cleanup_incomplete'
        if node:
            node.destroy_node()
        if context_ready:
            rclpy.shutdown()
        report['finished_monotonic'] = time.monotonic()
        save()
        print('AUTOWARE EVIDENCE: ' + str(report_path), flush=True)


if __name__ == '__main__':
    raise SystemExit(main())
