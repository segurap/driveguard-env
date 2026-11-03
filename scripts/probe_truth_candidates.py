"""Direct simulator-domain numeric capture; candidate reports are not scoring truth."""
import argparse
import json
import math
from pathlib import Path
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import PoseStamped
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import PointCloud2
from autoware_vehicle_msgs.msg import VelocityReport


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--seconds', type=int, default=60)
    args = parser.parse_args()
    rclpy.init()
    node = rclpy.create_node('driveguard_p105_candidates')
    samples = {'pose': [], 'velocity': []}
    observations = {'clock_count': 0, 'lidar_count': 0, 'nonfinite_count': 0}

    def json_safe(value):
        if isinstance(value, dict):
            return {key: json_safe(item) for key, item in value.items()}
        return repr(value) if isinstance(value, float) and not math.isfinite(value) else value

    def clock(msg):
        stamp = msg.clock.sec * 1000000000 + msg.clock.nanosec
        observations.setdefault('first_clock_ns', stamp)
        observations['last_clock_ns'] = stamp
        observations['clock_count'] += 1

    def lidar(msg):
        if msg.data and msg.width:
            observations['lidar_count'] += 1

    def receive(kind, msg):
        row = {'received_monotonic': time.monotonic(), 'frame_id': msg.header.frame_id,
               'stamp_ns': msg.header.stamp.sec * 1000000000 + msg.header.stamp.nanosec}
        if kind == 'pose':
            row['position_m'] = {axis: getattr(msg.pose.position, axis) for axis in ('x', 'y', 'z')}
            row['quaternion'] = {axis: getattr(msg.pose.orientation, axis) for axis in ('x', 'y', 'z', 'w')}
            row['quaternion_norm'] = math.sqrt(sum(v * v for v in row['quaternion'].values()))
            row['valid_orientation'] = abs(row['quaternion_norm'] - 1) < 1e-3
            values = [*row['position_m'].values(), *row['quaternion'].values()]
        else:
            row.update(longitudinal_mps=msg.longitudinal_velocity, lateral_mps=msg.lateral_velocity,
                       heading_rate_radps=msg.heading_rate,
                       planar_speed_mps=math.hypot(msg.longitudinal_velocity, msg.lateral_velocity))
            values = [row['longitudinal_mps'], row['lateral_mps'], row['heading_rate_radps']]
        observations['nonfinite_count'] += int(not all(math.isfinite(v) for v in values))
        if len(samples[kind]) < 20000:
            samples[kind].append(json_safe(row))
        else:
            observations['sample_cap_reached'] = True

    subscriptions = [node.create_subscription(cls, topic, callback, qos_profile_sensor_data)
        for cls, topic, callback in (
            (Clock, '/clock', clock), (PointCloud2, '/sensing/lidar/top/pointcloud_raw', lidar),
            (PoseStamped, '/sensing/gnss/pose', lambda msg: receive('pose', msg)),
            (VelocityReport, '/vehicle/status/velocity_status', lambda msg: receive('velocity', msg)))]
    started = time.monotonic()
    next_progress = started
    try:
        while time.monotonic() - started < args.seconds:
            rclpy.spin_once(node, timeout_sec=0.02)
            now = time.monotonic()
            if now >= next_progress:
                print(f"P1-05 CAPTURE: poses={len(samples['pose'])}, velocity={len(samples['velocity'])}; no commands", flush=True)
                next_progress = now + 5
            if len(samples['pose']) >= 20 and len(samples['velocity']) >= 20:
                break
        passed = (len(samples['pose']) >= 20 and len(samples['velocity']) >= 20
                  and observations['last_clock_ns'] > observations['first_clock_ns']
                  and observations['lidar_count'] >= 3 and not observations['nonfinite_count'])
        endpoints = {}
        for topic in ('/sensing/gnss/pose', '/vehicle/status/velocity_status'):
            endpoints[topic] = [{'node': ep.node_namespace.rstrip('/') + '/' + ep.node_name,
                                 'type': ep.topic_type, 'reliability': str(ep.qos_profile.reliability),
                                 'durability': str(ep.qos_profile.durability), 'depth': ep.qos_profile.depth}
                                for ep in node.get_publishers_info_by_topic(topic)]
        result = {'status': 'passed' if passed else 'failed', 'mode': 'p105_candidate_capture',
                  'scoring_ready': False, 'truth_qualified': False, 'commands_sent': False,
                  'elapsed_seconds': time.monotonic() - started, 'observations': observations,
                  'samples': samples, 'publishers': endpoints,
                  'limitations': ['GNSS is a faultable sensor, not independent truth',
                                  'Zero/non-unit quaternion is unavailable orientation, not heading zero',
                                  'Speed needs independent displacement/movement validation',
                                  'Collision and independent goal completion unavailable']}
        args.output.write_text(json.dumps(result, indent=2, allow_nan=False))
        print('P1-05 CANDIDATES: ' + result['status'] + '; scoring truth remains unqualified', flush=True)
        return 0 if passed else 1
    finally:
        for subscription in subscriptions:
            node.destroy_subscription(subscription)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    raise SystemExit(main())
