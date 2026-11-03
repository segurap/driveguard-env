"""Receive experimental simulator truth heartbeats; no movement or collision qualification."""
import argparse
import json
from pathlib import Path
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from std_msgs.msg import String
from truth_contract import StreamOrder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--seconds', type=int, default=60)
    parser.add_argument('--qualification', action='store_true')
    args = parser.parse_args()
    rclpy.init()
    node = rclpy.create_node('driveguard_p105_exporter_probe')
    frames, errors = [], []
    clock = []
    order = StreamOrder()

    def receive(message):
        try:
            frame = json.loads(message.data)
            if order.accept(frame) and not args.qualification:
                raise ValueError('Generation changed during stationary capture')
            frame['received_monotonic'] = time.monotonic()
            frames.append(frame)
        except (ValueError, KeyError, TypeError) as error:
            errors.append({'error': str(error), 'raw': message.data})

    sub = node.create_subscription(String, '/driveguard/ground_truth', receive, qos_profile_sensor_data)
    clock_sub = node.create_subscription(Clock, '/clock',
        lambda message: clock.append(message.clock.sec * 1000000000 + message.clock.nanosec), qos_profile_sensor_data)
    started = time.monotonic()
    try:
        while time.monotonic() - started < args.seconds:
            rclpy.spin_once(node, timeout_sec=0.05)
            if args.qualification:
                if sum(f.get('qualification_case') == 'complete' for f in frames) >= 3:
                    break
            elif len(frames) >= 30:
                break
        ordered = all(a['session_id'] == b['session_id'] and a['epoch'] == b['epoch']
                      and a['sequence'] < b['sequence'] for a, b in zip(frames, frames[1:]))
        passed = len(frames) >= 30 and not errors and (ordered or args.qualification) and len(clock) > 1 and clock[-1] > clock[0]
        if args.qualification:
            passed = passed and any(f.get('qualification_case') == 'complete' for f in frames)
        endpoints = [{'node': e.node_namespace.rstrip('/') + '/' + e.node_name, 'type': e.topic_type,
                      'reliability': str(e.qos_profile.reliability), 'durability': str(e.qos_profile.durability),
                      'depth': e.qos_profile.depth}
                     for e in node.get_publishers_info_by_topic('/driveguard/ground_truth')]
        result = {'status': 'passed' if passed else 'failed', 'mode': 'p105_exporter_stationary_capture',
                  'truth_qualified': False, 'scoring_ready': False, 'frames': frames, 'errors': errors,
                  'publishers': endpoints, 'sequence_ordered': ordered,
                  'scope': 'Heartbeat/numeric/quaternion capture only; movement, base_link mapping, reset and contacts unqualified'}
        if args.qualification:
            result['mode'] = 'p105_physics_qualification_capture'
            result['scope'] = 'Raw qualification fixture capture; acceptance requires separate physics review'
        args.output.write_text(json.dumps(result, indent=2, allow_nan=False))
        print(f"P1-05 EXPORTER: {result['status']}; {len(frames)} frames, {len(errors)} errors", flush=True)
        return 0 if passed else 1
    finally:
        node.destroy_subscription(sub)
        node.destroy_subscription(clock_sub)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    raise SystemExit(main())
