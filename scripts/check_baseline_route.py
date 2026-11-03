"""Container-side opt-in route acceptance; never requests engagement or mode change."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time

from review_localization_readiness import review


def preconditions(data, candidate):
    result = review(data)
    reasons = list(result['blockers'])
    topics, constants = data['topics'], data['state_constants']
    for name, field, expected in (('/api/operation_mode/state', 'mode', 'STOP'),
                                  ('/api/routing/state', 'state', 'UNSET')):
        value = constants.get(name, {}).get(expected)
        if value is None or topics.get(name, {}).get('last_sample', {}).get(field) != value:
            reasons.append(name + ' must be ' + expected)
    try:
        truth = json.loads(topics['/driveguard/ground_truth']['last_sample']['data'])
        if math.sqrt(sum(truth['linear_velocity_body_mps'][a]**2 for a in 'xyz')) > 0.1:
            reasons.append('Ego is moving')
        start = candidate['candidate']['start']
        if math.hypot(truth['position_m']['x']-start['x'], truth['position_m']['y']-start['y']) > 1:
            reasons.append('Ego is outside the candidate start region')
    except (KeyError, ValueError, TypeError):
        reasons.append('Valid truth/start unavailable')
    return reasons


def goals(value):
    if isinstance(value, dict):
        if isinstance(value.get('goal'), dict) and 'position' in value['goal']:
            yield value['goal']
        for item in value.values():
            yield from goals(item)
    elif isinstance(value, list):
        for item in value:
            yield from goals(item)


def validate_candidate(candidate):
    for name in ('start', 'goal'):
        pose = candidate['candidate'][name]
        if any(type(pose.get(k)) not in (int, float) or not math.isfinite(pose[k]) for k in ('x','y','z','yaw')):
            raise ValueError('Candidate poses must be finite map coordinates')
    distance = candidate['candidate']['forward_distance_m']
    if type(distance) not in (int, float) or not 0 < distance <= 50:
        raise ValueError('Candidate exceeds bounded route-check distance')


def main():
    import rclpy
    from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy, qos_profile_sensor_data
    from rosidl_runtime_py.convert import message_to_ordereddict
    from rosidl_runtime_py.utilities import get_message, get_service

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--seconds', required=True, type=int)
    args = parser.parse_args()
    candidate = json.loads(args.candidate.read_text())
    validate_candidate(candidate)
    source_map = Path('/home/dev/autoware_map/Shinjuku-Map/map/lanelet2_map.osm')
    expected = next(v['sha256'] for v in candidate['inputs'] if v['path'].replace('\\', '/').endswith('/lanelet2_map.osm'))
    if hashlib.sha256(source_map.read_bytes()).hexdigest() != expected:
        raise RuntimeError('Candidate map hash differs from installed map')
    report = {'status': 'waiting', 'route_requested': False, 'engage_requested': False,
              'candidate': candidate, 'observed': {'topics': {}, 'state_constants': {}},
              'scope': 'One route acceptance request only; no engagement or driving qualification'}
    rclpy.init()
    node = rclpy.create_node('driveguard_p106_route_acceptance')
    subs, subscribed = [], set()
    names = {'/clock', '/tf', '/tf_static', '/driveguard/ground_truth', '/localization/kinematic_state',
             '/api/localization/initialization_state', '/api/operation_mode/state', '/api/routing/state', '/api/routing/route'}
    service_type = get_service('autoware_adapi_v1_msgs/srv/SetRoutePoints')
    client = node.create_client(service_type, '/api/routing/set_route_points')
    future, request_time, stable_since = None, None, None
    started = time.monotonic()
    next_discovery, next_log = started, started

    def save():
        args.output.write_text(json.dumps(report, indent=2))

    def receive(name, message):
        sample = message_to_ordereddict(message)
        item = report['observed']['topics'].setdefault(name, {})
        item.update(last_sample=sample, last_monotonic=time.monotonic())
        if name in ('/tf', '/tf_static'):
            edges = item.setdefault('edges', {})
            for transform in sample['transforms']:
                edges[transform['header']['frame_id']+' -> '+transform['child_frame_id']] = transform

    try:
        while time.monotonic()-started < args.seconds:
            rclpy.spin_once(node, timeout_sec=0.01)
            now = time.monotonic()
            if now >= next_discovery:
                for name, types in node.get_topic_names_and_types():
                    if name not in names or name in subscribed or len(types) != 1:
                        continue
                    cls = get_message(types[0])
                    offered = node.get_publishers_info_by_topic(name)
                    latched = name == '/tf_static' or any(e.qos_profile.durability == DurabilityPolicy.TRANSIENT_LOCAL for e in offered)
                    qos = QoSProfile(depth=100, reliability=ReliabilityPolicy.RELIABLE, durability=DurabilityPolicy.TRANSIENT_LOCAL) if latched else qos_profile_sensor_data
                    subs.append(node.create_subscription(cls, name, lambda msg, name=name: receive(name, msg), qos))
                    subscribed.add(name)
                    report['observed']['state_constants'][name] = {k:getattr(cls,k) for k in dir(cls) if k.isupper() and isinstance(getattr(cls,k), int)}
                next_discovery = now+1
            topics = report['observed']['topics']
            if future is None:
                reasons = preconditions(report['observed'], candidate)
                for name in ('/driveguard/ground_truth', '/localization/kinematic_state', '/clock'):
                    if now-topics.get(name, {}).get('last_monotonic', 0) > 0.5:
                        reasons.append(name+' is stale')
                report['waiting_for'] = reasons
                stable_since = (stable_since if stable_since is not None else now) if not reasons else None
                if stable_since is not None and now-stable_since >= 2 and client.service_is_ready():
                    request = service_type.Request()
                    clock = topics['/clock']['last_sample']['clock']
                    request.header.frame_id = 'map'
                    request.header.stamp.sec, request.header.stamp.nanosec = clock['sec'], clock['nanosec']
                    goal = candidate['candidate']['goal']
                    for axis in 'xyz':
                        setattr(request.goal.position, axis, goal[axis])
                    request.goal.orientation.z, request.goal.orientation.w = math.sin(goal['yaw']/2), math.cos(goal['yaw']/2)
                    request.option.allow_goal_modification = False
                    report.update(route_requested=True, request=message_to_ordereddict(request), status='request_sent')
                    save()  # Retain intent before the external service call.
                    request_time = now
                    future = client.call_async(request)
                    print('P1-06 ROUTE: one set_route_points request sent; engagement disabled', flush=True)
            elif future.done():
                response = future.result()
                report['response'] = message_to_ordereddict(response)
                if not response.status.success:
                    raise RuntimeError('Route service rejected request: '+response.status.message)
                state = topics.get('/api/routing/state', {})
                value = report['observed']['state_constants'].get('/api/routing/state', {}).get('SET')
                route = topics.get('/api/routing/route', {})
                matching = [g for g in goals(route.get('last_sample', {})) if math.sqrt(sum(
                    (g['position'][a]-candidate['candidate']['goal'][a])**2 for a in 'xyz')) <= 0.1]
                if (value is not None and state.get('last_sample', {}).get('state') == value and matching
                        and route.get('last_monotonic', 0) >= request_time):
                    report['status'] = 'route_accepted'
                    save()
                    print('P1-06 ROUTE: accepted, SET state and published goal verified; no engagement', flush=True)
                    return 0
            if now >= next_log:
                print('P1-06 ROUTE: '+report['status']+'; '+str(report.get('waiting_for', [])), flush=True)
                save()
                next_log = now+10
        raise RuntimeError('Route acceptance deadline exceeded')
    except Exception as error:
        report.update(status='failed', error=str(error))
        save()
        print('P1-06 ROUTE FAILED: '+str(error), flush=True)
        return 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    raise SystemExit(main())
