"""Bounded ROS 2 receiver; run inside the pinned container with its ROS environment."""

import argparse
import json
from pathlib import Path
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import PointCloud2
from sensor_msgs.msg import Imu
from sensor_msgs.msg import Image, CameraInfo
from std_msgs.msg import String
from rclpy.serialization import serialize_message


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seconds", type=int, default=100)
    parser.add_argument("--sustained", action="store_true")
    parser.add_argument('--require-truth', action='store_true', help='Require ten validated independent truth frames')
    parser.add_argument('--payload-metadata', action='store_true', help='Require one camera/raw-ex metadata sample')
    parser.add_argument("--max-silence", type=float, default=5.0)
    parser.add_argument("--node-name", default="driveguard_phase1_receiver")
    parser.add_argument("--canary-token", default="")
    parser.add_argument("--trace-timestamps", action="store_true",
                        help="Trace clock/raw IMU at the local receiver; does not qualify IMU freshness")
    args = parser.parse_args()
    try:
        rclpy.init()
        node = rclpy.create_node(args.node_name)
    except Exception as error:
        args.output.write_text(json.dumps({"status": "failed", "error": str(error)}), encoding="utf-8")
        print("Receiver initialization failed: " + str(error), flush=True)
        return 1
    observations = {}
    payload_metadata = {}
    subscriptions = []
    truth_frames, truth_errors = [], []
    if args.require_truth:
        from truth_contract import StreamOrder
        order = StreamOrder()

        def observe_truth(message):
            try:
                frame = json.loads(message.data)
                if order.accept(frame):
                    raise ValueError('Truth generation changed during transport check')
                if frame.get('qualification_case') != 'normal':
                    raise ValueError('Fixture truth is not a normal baseline source')
                truth_frames.append(frame)
            except (ValueError, KeyError, TypeError) as error:
                truth_errors.append(str(error))
        subscriptions.append(node.create_subscription(String, '/driveguard/ground_truth', observe_truth, qos_profile_sensor_data))
    trace = None
    if args.trace_timestamps:
        # Other callers copy only this probe into their session, so keep this optional.
        from timestamp_trace import TraceWriter
        trace = TraceWriter(args.output.parent / 'observer-timestamps.jsonl', 'observer_local')
    if args.canary_token:
        canary = node.create_publisher(String, "/driveguard/transport_probe", 1)

        def publish_canary():
            message = String()
            message.data = args.canary_token
            canary.publish(message)

        node.create_timer(0.5, publish_canary)

    def observe(topic, message):
        now = time.monotonic()
        if trace and isinstance(message, (Clock, Imu)):
            stamp = message.clock if isinstance(message, Clock) else message.header.stamp
            trace.record(topic, stamp.sec * 1000000000 + stamp.nanosec,
                         '' if isinstance(message, Clock) else message.header.frame_id,
                         serialize_message(message), now)
        value = observations.setdefault(topic, {"count": 0, "first_received": now})
        if value["count"]:
            value["max_receive_gap_seconds"] = max(value.get("max_receive_gap_seconds", 0),
                                                    now - value["last_received"])
        value["count"] += 1
        value["last_received"] = now
        if isinstance(message, Clock):
            stamp = message.clock.sec * 1_000_000_000 + message.clock.nanosec
            if "last_clock_ns" not in value or stamp > value["last_clock_ns"]:
                if "last_clock_advance_received" in value:
                    value["max_clock_advance_gap_seconds"] = max(
                        value.get("max_clock_advance_gap_seconds", 0), now - value["last_clock_advance_received"])
                value["last_clock_advance_received"] = now
            if stamp < value.get("last_clock_ns", stamp):
                value["backward_clock_steps"] = value.get("backward_clock_steps", 0) + 1
            value.setdefault("first_clock_ns", stamp)
            value["last_clock_ns"] = stamp
        elif isinstance(message, Imu):
            value.update(frame_id=message.header.frame_id,
                         last_header_stamp_ns=message.header.stamp.sec * 1000000000 + message.header.stamp.nanosec)
        else:
            value.update(frame_id=message.header.frame_id, width=message.width, height=message.height,
                         data_bytes=len(message.data), point_step=message.point_step,
                         row_step=message.row_step, is_bigendian=message.is_bigendian,
                         fields=[{'name': f.name, 'offset': f.offset, 'datatype': f.datatype, 'count': f.count}
                                 for f in message.fields],
                         stamp_sec=message.header.stamp.sec, stamp_nanosec=message.header.stamp.nanosec)

    for topic, message_type in (("/clock", Clock), ("/sensing/lidar/top/pointcloud_raw", PointCloud2)):
        subscriptions.append(node.create_subscription(
            message_type, topic, lambda message, name=topic: observe(name, message), qos_profile_sensor_data))
    if trace:
        subscriptions.append(node.create_subscription(
            Imu, '/sensing/imu/tamagawa/imu_raw',
            lambda message: observe('/sensing/imu/tamagawa/imu_raw', message), qos_profile_sensor_data))
    if args.payload_metadata:
        metadata_subscriptions = {}

        def receive_metadata(topic, message):
            value = {'frame_id': message.header.frame_id, 'stamp_sec': message.header.stamp.sec,
                     'stamp_nanosec': message.header.stamp.nanosec, 'width': message.width, 'height': message.height}
            if isinstance(message, Image):
                value.update(encoding=message.encoding, step=message.step, data_bytes=len(message.data))
            elif isinstance(message, PointCloud2):
                value.update(point_step=message.point_step, row_step=message.row_step, data_bytes=len(message.data),
                             fields=[{'name': f.name, 'offset': f.offset, 'datatype': f.datatype, 'count': f.count}
                                     for f in message.fields])
            else:
                value.update(distortion_model=message.distortion_model, k=list(message.k), d=list(message.d))
            payload_metadata[topic] = value
            node.destroy_subscription(metadata_subscriptions.pop(topic))

        for topic, cls in (('/sensing/camera/traffic_light/image_raw', Image),
                           ('/sensing/camera/traffic_light/camera_info', CameraInfo),
                           ('/sensing/lidar/top/pointcloud_raw_ex', PointCloud2)):
            metadata_subscriptions[topic] = node.create_subscription(
                cls, topic, lambda msg, topic=topic: receive_metadata(topic, msg), qos_profile_sensor_data)
    started = time.monotonic()
    next_status = started
    try:
        while time.monotonic() - started < args.seconds:
            rclpy.spin_once(node, timeout_sec=0.2)
            clock = observations.get("/clock", {})
            lidar = observations.get("/sensing/lidar/top/pointcloud_raw", {})
            if time.monotonic() >= next_status:
                print(f"RECEIVER: clock={clock.get('count', 0)}, lidar={lidar.get('count', 0)} samples", flush=True)
                next_status = time.monotonic() + 10
            if (not args.sustained and clock.get("last_clock_ns", 0) > clock.get("first_clock_ns", 0)
                    and lidar.get("count", 0) >= 3 and lidar.get("data_bytes", 0) > 0
                    and (not args.payload_metadata or len(payload_metadata) == 3)
                    and (not args.require_truth or len(truth_frames) >= 10)):
                break
        endpoints = {}
        topics = node.get_topic_names_and_types()
        for name, _ in topics:
            endpoints[name] = [{
                "node_name": endpoint.node_name, "node_namespace": endpoint.node_namespace,
                "topic_type": endpoint.topic_type, "reliability": str(endpoint.qos_profile.reliability),
                "durability": str(endpoint.qos_profile.durability), "depth": endpoint.qos_profile.depth,
            } for endpoint in node.get_publishers_info_by_topic(name)]
        clock = observations.get("/clock", {})
        lidar = observations.get("/sensing/lidar/top/pointcloud_raw", {})
        passed = (clock.get("last_clock_ns", 0) > clock.get("first_clock_ns", 0)
                  and lidar.get("count", 0) >= 3 and lidar.get("data_bytes", 0) > 0
                  and (not args.payload_metadata or len(payload_metadata) == 3)
                  and (not args.require_truth or (len(truth_frames) >= 10 and not truth_errors)))
        finished = time.monotonic()
        for value in observations.values():
            span = value["last_received"] - value["first_received"]
            value["receive_span_seconds"] = span
            value["wall_receive_hz"] = (value["count"] - 1) / span if span > 0 else None
            value["final_silence_seconds"] = finished - value["last_received"]
        if args.sustained:
            clock["final_clock_stall_seconds"] = finished - clock.get("last_clock_advance_received", started)
            passed = (passed and clock.get("backward_clock_steps", 0) == 0
                      and clock["final_clock_stall_seconds"] <= args.max_silence
                      and clock.get("max_clock_advance_gap_seconds", 0) <= args.max_silence and all(
                value.get("receive_span_seconds", 0) >= args.seconds / 2
                and value.get("final_silence_seconds", args.seconds) <= args.max_silence
                and value.get("max_receive_gap_seconds", args.seconds) <= args.max_silence
                for value in (clock, lidar)))
        report = {"status": "passed" if passed else "failed", "observations": observations,
                  'payload_metadata': payload_metadata,
                  "nodes": node.get_node_names_and_namespaces(),
                  "mode": "sustained" if args.sustained else "startup",
                  "criteria": {"observation_seconds": args.seconds, "max_silence_seconds": args.max_silence,
                               "minimum_receive_span_seconds": args.seconds / 2 if args.sustained else 0,
                               "note": "Liveness checks only; no calibrated rate/latency/drop-rate acceptance"},
                  "topics": topics, "publishers": endpoints, "services": node.get_service_names_and_types(),
                  "elapsed_seconds": time.monotonic() - started,
                  "scope": "Windows-to-container clock and LiDAR delivery only; driving/ground truth unvalidated"}
        if trace:
            trace.flush()
            report['timestamp_trace'] = trace.status()
        report.update(truth_required=args.require_truth, truth_frames=truth_frames, truth_errors=truth_errors)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2), flush=True)
        return 0 if passed else 1
    finally:
        if trace:
            trace.close()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
