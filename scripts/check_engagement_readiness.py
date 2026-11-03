"""Passive P1-06 engagement readiness gate; never changes mode or engages."""

import argparse
import json
import math
from pathlib import Path
import time


def readiness_reasons(topics, constants, bridge, now):
    reasons = []
    expected = (
        ('/api/localization/initialization_state', 'state', 'INITIALIZED'),
        ('/api/routing/state', 'state', 'SET'),
    )
    for name, field, label in expected:
        if topics.get(name, {}).get('last_sample', {}).get(field) != constants.get(name, {}).get(label):
            reasons.append(name + ' must be ' + label)
    mode = topics.get('/api/operation_mode/state', {}).get('last_sample', {})
    if mode.get('is_in_transition') is not False:
        reasons.append('operation mode is transitioning or unavailable')
    if mode.get('is_autoware_control_enabled') is not True:
        reasons.append('Autoware control is not enabled')
    if mode.get('is_autonomous_mode_available') is not True:
        reasons.append('autonomous mode is not available')
    trajectory = topics.get('/planning/trajectory', {})
    if not trajectory.get('last_sample', {}).get('points'):
        reasons.append('nonempty planning trajectory unavailable')
    for name in ('/clock', '/driveguard/ground_truth', '/localization/kinematic_state', '/planning/trajectory'):
        if now - topics.get(name, {}).get('last_monotonic', 0) > 0.5:
            reasons.append(name + ' is stale')
    try:
        truth = json.loads(topics['/driveguard/ground_truth']['last_sample']['data'])
        speed = math.sqrt(sum(truth['linear_velocity_body_mps'][axis] ** 2 for axis in 'xyz'))
        if speed > 0.1:
            reasons.append('ego speed exceeds 0.1 m/s')
    except (KeyError, TypeError, ValueError):
        reasons.append('valid ground truth unavailable')
    matched = bridge.get('matched_destination_readers', {})
    for topic in ('/control/command/control_cmd', '/control/command/gear_cmd',
                  '/control/command/hazard_lights_cmd', '/control/command/turn_indicators_cmd'):
        if matched.get(topic, 0) < 1:
            reasons.append('no matched AWSIM reader for ' + topic)
    if bridge.get('commands_enabled') is not True:
        reasons.append('bridge command forwarding is disabled')
    return reasons


def main():
    import rclpy
    from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
    from rosidl_runtime_py.convert import message_to_ordereddict
    from rosidl_runtime_py.utilities import get_message

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--seconds', required=True, type=int)
    args = parser.parse_args()
    report = {'status': 'waiting', 'mode_change_requested': False, 'engage_requested': False,
              'scope': 'Passive readiness only; no mode change, engagement or vehicle command'}
    rclpy.init()
    node = rclpy.create_node('driveguard_p106_engagement_readiness')
    topics, constants, subscriptions, subscribed = {}, {}, [], set()
    names = {'/clock', '/driveguard/ground_truth', '/localization/kinematic_state',
             '/api/localization/initialization_state', '/api/operation_mode/state',
             '/api/routing/state', '/planning/trajectory'}
    started, stable_since, next_discovery, next_log = time.monotonic(), None, 0.0, 0.0

    def save():
        args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')

    def receive(name, message):
        topics[name] = {'last_sample': message_to_ordereddict(message),
                        'last_monotonic': time.monotonic()}

    try:
        while time.monotonic() - started < args.seconds:
            rclpy.spin_once(node, timeout_sec=0.05)
            now = time.monotonic()
            if now >= next_discovery:
                for name, types in node.get_topic_names_and_types():
                    if name not in names or name in subscribed or len(types) != 1:
                        continue
                    cls = get_message(types[0])
                    offered = node.get_publishers_info_by_topic(name)
                    latched = any(info.qos_profile.durability == DurabilityPolicy.TRANSIENT_LOCAL
                                  for info in offered)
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
            report.update(waiting_for=reasons, topics=topics, state_constants=constants,
                          bridge_command_readers=bridge.get('matched_destination_readers', {}))
            stable_since = (stable_since if stable_since is not None else now) if not reasons else None
            if stable_since is not None and now - stable_since >= 2:
                report['status'] = 'ready'
                save()
                print('P1-06 ENGAGEMENT READINESS: ready for guarded mode-change test; no request sent', flush=True)
                return 0
            if now >= next_log:
                print('P1-06 ENGAGEMENT READINESS: waiting; ' + str(reasons), flush=True)
                save()
                next_log = now + 10
        raise RuntimeError('readiness deadline exceeded: ' + str(report.get('waiting_for', [])))
    except Exception as error:
        report.update(status='not_ready', error=str(error))
        save()
        print('P1-06 ENGAGEMENT READINESS: not ready; ' + str(error), flush=True)
        return 1
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    raise SystemExit(main())
