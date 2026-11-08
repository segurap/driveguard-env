"""Abort-first P1-06 simulator engagement probe with mandatory STOP verification."""

import argparse
import json
import math
from pathlib import Path
import time

from check_engagement_readiness import readiness_reasons
from truth_goal import GoalContract, GoalTracker


WATCHED = {'/clock', '/driveguard/ground_truth', '/localization/kinematic_state',
           '/api/localization/initialization_state', '/api/operation_mode/state',
           '/api/routing/state', '/planning/trajectory'}
MINIMUM_MEMORY_AVAILABLE_KIB = 512 * 1024


def parse_memory_available_kib(content):
    for line in content.splitlines():
        if line.startswith('MemAvailable:'):
            return int(line.split()[1])
    raise ValueError('MemAvailable missing')


def memory_available_kib(path=Path('/proc/meminfo')):
    return parse_memory_available_kib(path.read_text(encoding='utf-8'))


def truth_state(topics):
    truth = json.loads(topics['/driveguard/ground_truth']['last_sample']['data'])
    velocity = truth['linear_velocity_body_mps']
    position = truth['position_m']
    speed = math.sqrt(sum(velocity[axis] ** 2 for axis in 'xyz'))
    return speed, tuple(position[axis] for axis in 'xyz')


def goal_tracker_from_candidate(candidate):
    goal = candidate['candidate']['goal']
    return GoalTracker(GoalContract(x=goal['x'], y=goal['y'], z=goal['z'], yaw=goal['yaw']))


def unseen_sample(topics, name, previous_token):
    """Return one callback-delivered sample once, not once per faster control-loop iteration."""
    entry = topics.get(name, {})
    token = entry.get('last_monotonic')
    if token is None or token == previous_token:
        return None, previous_token
    return entry.get('last_sample'), token


def validate_velocity_limit(velocity_limit, maximum_speed):
    """Keep the planning cap strictly below the independent hard-abort guard."""
    if velocity_limit <= 0:
        raise ValueError('velocity limit must be positive')
    if velocity_limit >= maximum_speed:
        raise ValueError('velocity limit must be below the maximum-speed abort guard')
    return velocity_limit


def expected_route_arrival_transition(route_completion, autonomous, stopped):
    """Allow Autoware's normal arrival transition while independent truth proves dwell."""
    return route_completion and not autonomous and stopped


def abort_reasons(topics, now, start_position, maximum_speed, maximum_distance, available_memory_kib=None):
    reasons = []
    for name in ('/clock', '/driveguard/ground_truth', '/localization/kinematic_state', '/planning/trajectory'):
        if now - topics.get(name, {}).get('last_monotonic', 0) > 0.5:
            reasons.append(name + ' is stale')
    try:
        speed, position = truth_state(topics)
        distance = math.dist(position, start_position)
        if speed > maximum_speed:
            reasons.append(f'ego speed {speed:.3f} m/s exceeds {maximum_speed:.3f} m/s')
        if distance > maximum_distance:
            reasons.append(f'ego displacement {distance:.3f} m exceeds {maximum_distance:.3f} m')
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        reasons.append('valid ground truth unavailable')
    if available_memory_kib is not None and available_memory_kib < MINIMUM_MEMORY_AVAILABLE_KIB:
        reasons.append(f'MemAvailable {available_memory_kib / 1024:.0f} MiB is below 512 MiB')
    return reasons


def main():
    import rclpy
    from autoware_internal_planning_msgs.msg import VelocityLimit, VelocityLimitClearCommand
    from autoware_adapi_v1_msgs.srv import ChangeOperationMode
    from tier4_vehicle_msgs.msg import VehicleEmergencyStamped
    from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
    from rosidl_runtime_py.convert import message_to_ordereddict
    from rosidl_runtime_py.utilities import get_message

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--seconds', required=True, type=int)
    parser.add_argument('--engaged-seconds', type=float, default=3.0)
    parser.add_argument('--maximum-speed', type=float, default=2.0)
    parser.add_argument('--maximum-distance', type=float, default=2.0)
    parser.add_argument('--velocity-limit', type=float,
                        help='Route-completion planning cap; must be below --maximum-speed')
    parser.add_argument('--goal-candidate', type=Path,
                        help='Complete this frozen candidate goal using independent truth before STOP')
    parser.add_argument('--capture-evidence', action='store_true',
                        help='Passively capture baseline truth after autonomous readiness; requires a goal')
    parser.add_argument('--emergency-after-seconds', type=float, default=2.0,
                        help='Escalate a moving STOP to emergency after this delay (default: 2)')
    args = parser.parse_args()
    if args.emergency_after_seconds < 0:
        parser.error('--emergency-after-seconds must be nonnegative')
    route_completion = args.goal_candidate is not None
    if args.capture_evidence and not route_completion:
        parser.error('--capture-evidence requires --goal-candidate')
    capture_type = None
    if args.capture_evidence:
        from driveguard_core.capture import BaselineCapture
        capture_type = BaselineCapture
    if route_completion:
        if args.velocity_limit is None:
            parser.error('--velocity-limit is required with --goal-candidate')
        try:
            validate_velocity_limit(args.velocity_limit, args.maximum_speed)
        except ValueError as error:
            parser.error(str(error))
    goal_tracker = goal_tracker_from_candidate(json.loads(args.goal_candidate.read_text())) if route_completion else None
    report = {'status': 'waiting', 'scope': ('Guarded route completion with independent-truth goal and STOP fallback'
              if route_completion else 'Simulator-only bounded autonomous-mode transition with STOP fallback'),
              'mode_change_requested': False, 'engage_requested': False, 'stop_requested': False,
              'disable_control_requested': False, 'limits': {'engaged_seconds': args.engaged_seconds,
              'maximum_speed_mps': args.maximum_speed, 'maximum_distance_m': args.maximum_distance,
              'minimum_memory_available_mib': 512,
              'emergency_after_seconds': args.emergency_after_seconds}}
    if route_completion:
        report['limits']['planning_velocity_limit_mps'] = args.velocity_limit
    report['route_completion_requested'] = route_completion
    rclpy.init()
    node = rclpy.create_node('driveguard_p106_controlled_engagement')
    topics, constants, subscriptions, subscribed = {}, {}, [], set()
    clients = {name: node.create_client(ChangeOperationMode, '/api/operation_mode/' + name)
               for name in ('change_to_autonomous', 'change_to_stop', 'disable_autoware_control')}
    command_qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                             durability=DurabilityPolicy.TRANSIENT_LOCAL)
    emergency_publisher = node.create_publisher(
        VehicleEmergencyStamped, '/control/command/emergency_cmd', command_qos)
    velocity_limit_publisher = node.create_publisher(
        VelocityLimit, '/planning/scenario_planning/max_velocity_candidates', command_qos)
    velocity_limit_clear_publisher = node.create_publisher(
        VelocityLimitClearCommand, '/planning/scenario_planning/clear_velocity_limit', command_qos)
    started, stable_since, next_discovery, next_log = time.monotonic(), None, 0.0, 0.0
    autonomous_requested = False
    velocity_limit_applied = False
    capture = None

    def save():
        report['topics'] = topics
        if args.capture_evidence:
            from driveguard_core.capture import save_capture
            save_capture(capture, args.output.parent / 'baseline-evidence.json', report)
        args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')

    def receive(name, message):
        topics[name] = {'last_sample': message_to_ordereddict(message), 'last_monotonic': time.monotonic()}

    def call(name, timeout=3.0):
        client = clients[name]
        if not client.wait_for_service(timeout_sec=timeout):
            raise RuntimeError(name + ' service unavailable')
        future = client.call_async(ChangeOperationMode.Request())
        deadline = time.monotonic() + timeout
        while rclpy.ok() and not future.done() and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.05)
        if not future.done():
            raise RuntimeError(name + ' service timed out')
        response = future.result()
        result = message_to_ordereddict(response)
        report.setdefault('service_responses', {})[name] = result
        if result.get('status', {}).get('success') is not True:
            raise RuntimeError(name + ' rejected: ' + json.dumps(result))

    def mode_is(label):
        sample = topics.get('/api/operation_mode/state', {}).get('last_sample', {})
        return sample.get('mode') == constants.get('/api/operation_mode/state', {}).get(label)

    def wait_for_mode(label, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.05)
            if mode_is(label):
                return True
        return False

    def publish_emergency(enabled):
        message = VehicleEmergencyStamped()
        message.stamp = node.get_clock().now().to_msg()
        message.emergency = enabled
        emergency_publisher.publish(message)
        report['emergency_brake_publish_count'] = report.get('emergency_brake_publish_count', 0) + 1

    def apply_velocity_limit(timeout=5.0):
        deadline = time.monotonic() + timeout
        while rclpy.ok() and time.monotonic() < deadline:
            if velocity_limit_publisher.get_subscription_count() > 0:
                message = VelocityLimit()
                message.stamp = node.get_clock().now().to_msg()
                message.max_velocity = args.velocity_limit
                message.sender = node.get_name()
                velocity_limit_publisher.publish(message)
                report.update(velocity_limit_requested=True,
                              velocity_limit_subscription_count=
                              velocity_limit_publisher.get_subscription_count())
                return
            rclpy.spin_once(node, timeout_sec=0.05)
        raise RuntimeError('planner velocity-limit subscription unavailable')

    def clear_velocity_limit():
        message = VelocityLimitClearCommand()
        message.stamp = node.get_clock().now().to_msg()
        message.command = True
        message.sender = node.get_name()
        velocity_limit_clear_publisher.publish(message)
        report['velocity_limit_cleared'] = True

    try:
        while time.monotonic() - started < args.seconds:
            rclpy.spin_once(node, timeout_sec=0.05)
            now = time.monotonic()
            if now >= next_discovery:
                for name, types in node.get_topic_names_and_types():
                    if name not in WATCHED or name in subscribed or len(types) != 1:
                        continue
                    cls = get_message(types[0])
                    offered = node.get_publishers_info_by_topic(name)
                    latched = any(info.qos_profile.durability == DurabilityPolicy.TRANSIENT_LOCAL for info in offered)
                    qos = (QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE,
                                      durability=DurabilityPolicy.TRANSIENT_LOCAL)
                           if latched else qos_profile_sensor_data)
                    subscriptions.append(node.create_subscription(
                        cls, name, lambda message, name=name: receive(name, message), qos))
                    subscribed.add(name)
                    constants[name] = {key: getattr(cls, key) for key in dir(cls)
                                       if key.isupper() and isinstance(getattr(cls, key), int)}
                next_discovery = now + 1
            try:
                bridge = json.loads((args.session / 'bridge.json').read_text())
            except (OSError, ValueError):
                bridge = {}
            reasons = readiness_reasons(topics, constants, bridge, now)
            available_memory = memory_available_kib()
            report['memory_available_mib'] = round(available_memory / 1024, 1)
            if available_memory < MINIMUM_MEMORY_AVAILABLE_KIB:
                reasons.append(f'MemAvailable {available_memory / 1024:.0f} MiB is below 512 MiB')
            report['readiness_reasons'] = reasons
            stable_since = (stable_since if stable_since is not None else now) if not reasons else None
            if stable_since is not None and now - stable_since >= 2:
                break
            if now >= next_log:
                print('P1-06 CONTROLLED ENGAGEMENT: waiting; ' + str(reasons), flush=True)
                save()
                next_log = now + 10
        else:
            raise RuntimeError('readiness deadline exceeded')

        start_speed, start_position = truth_state(topics)
        if route_completion:
            apply_velocity_limit()
            velocity_limit_applied = True
        report.update(start_speed_mps=start_speed, start_position_m=start_position,
                      mode_change_requested=True, engage_requested=True)
        save()
        autonomous_requested = True
        call('change_to_autonomous')
        if not wait_for_mode('AUTONOMOUS', 5):
            raise RuntimeError('AUTONOMOUS mode was not observed')
        report['autonomous_observed'] = True
        engaged_started = time.monotonic()
        if capture_type:
            capture = capture_type(engaged_started, topics, args.engaged_seconds)
        maximum_observed_speed, maximum_observed_distance = 0.0, 0.0
        last_goal_truth_token = None
        while time.monotonic() - engaged_started < args.engaged_seconds:
            rclpy.spin_once(node, timeout_sec=0.05)
            now = time.monotonic()
            if capture:
                capture.update(topics, now)
            available_memory = memory_available_kib()
            report['memory_available_mib'] = round(available_memory / 1024, 1)
            reasons = abort_reasons(
                topics, now, start_position, args.maximum_speed, args.maximum_distance, available_memory)
            speed, position = truth_state(topics)
            maximum_observed_speed = max(maximum_observed_speed, speed)
            maximum_observed_distance = max(maximum_observed_distance, math.dist(position, start_position))
            if reasons:
                raise RuntimeError('abort guard: ' + '; '.join(reasons))
            if route_completion:
                sample, last_goal_truth_token = unseen_sample(
                    topics, '/driveguard/ground_truth', last_goal_truth_token)
                if sample is not None:
                    try:
                        goal_state = goal_tracker.observe(json.loads(sample['data']))
                        report['goal_tracker_state'] = goal_state
                        if goal_state is True:
                            report['goal_completed'] = True
                            if capture:
                                capture.goal_completed()
                            break
                    finally:
                        report['dropped_reordered_truth_samples'] = goal_tracker.dropped_reordered
            autonomous = mode_is('AUTONOMOUS')
            if expected_route_arrival_transition(route_completion, autonomous, mode_is('STOP')):
                report['automatic_stop_observed'] = True
            elif not autonomous:
                raise RuntimeError('AUTONOMOUS mode exited during bounded observation')
        else:
            if route_completion:
                raise RuntimeError('route-completion deadline exceeded')
        report.update(maximum_observed_speed_mps=maximum_observed_speed,
                      maximum_observed_distance_m=maximum_observed_distance,
                      engaged_observation_seconds=time.monotonic() - engaged_started)
    except KeyboardInterrupt:
        report.update(status='aborting', error='operator interrupted controlled engagement')
    except Exception as error:
        report.update(status='aborting', error=str(error))
    finally:
        if autonomous_requested:
            try:
                report['stop_requested'] = True
                if capture and not report.get('goal_completed'):
                    capture.request_stop()
                call('change_to_stop')
                if capture and capture.aborted:
                    capture.stop_delivered(True)
            except Exception as stop_error:
                if capture and capture.aborted:
                    capture.stop_delivered(False)
                report['stop_error'] = str(stop_error)
                try:
                    report['disable_control_requested'] = True
                    call('disable_autoware_control')
                except Exception as disable_error:
                    report['disable_control_error'] = str(disable_error)
            stop_started = time.monotonic()
            stop_deadline, stopped_since = stop_started + 15, None
            while time.monotonic() < stop_deadline:
                rclpy.spin_once(node, timeout_sec=0.05)
                try:
                    speed, _ = truth_state(topics)
                except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                    speed = math.inf
                stopped = mode_is('STOP') and speed <= 0.1
                stopped_since = (stopped_since if stopped_since is not None else time.monotonic()) if stopped else None
                if stopped_since is not None and time.monotonic() - stopped_since >= 2:
                    report.update(stop_confirmed=True, final_speed_mps=speed)
                    if report.get('emergency_brake_requested'):
                        publish_emergency(False)
                        report['emergency_brake_cleared'] = True
                    break
                if time.monotonic() - stop_started >= args.emergency_after_seconds and speed > 0.1:
                    report['emergency_brake_requested'] = True
                    publish_emergency(True)
            else:
                report.update(stop_confirmed=False, final_speed_mps=speed)
                if not report['disable_control_requested']:
                    try:
                        report['disable_control_requested'] = True
                        call('disable_autoware_control')
                    except Exception as disable_error:
                        report['disable_control_error'] = str(disable_error)
        if velocity_limit_applied:
            clear_velocity_limit()
        successful = (report.get('autonomous_observed') is True and report.get('stop_confirmed') is True
                      and (not route_completion or report.get('goal_completed') is True) and 'error' not in report)
        report['status'] = 'passed' if successful else 'failed'
        save()
        print('P1-06 CONTROLLED ENGAGEMENT: ' + report['status'] + '; STOP confirmed=' +
              str(report.get('stop_confirmed', False)), flush=True)
        node.destroy_node()
        rclpy.shutdown()
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
