"""Allowlisted transport adapter: TCP domain 42 <-> local UDP domain 43.

Run inside the pinned container after sourcing Autoware's message packages.
Control forwarding is opt-in. This is not a fault injector or a safety controller.
"""

import argparse
import json
import os
from pathlib import Path
import signal
import time
from threading import Lock

from rclpy.context import Context
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from rosidl_runtime_py.utilities import get_message
from std_msgs.msg import String
from rclpy.serialization import serialize_message
from timestamp_trace import TOPICS, TraceWriter
from camera_publish_worker import CameraProcess, camera_payload
from process_exit_observer import parse_stat
from bounded_publish_worker import BoundedPublishWorker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--routes", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seconds", type=int, default=180)
    parser.add_argument("--enable-commands", action="store_true")
    parser.add_argument("--probe-token", default="")
    parser.add_argument("--isolate-camera", action="store_true",
                        help="Diagnostic image publisher process with one pending item and counted drop-newest overflow")
    parser.add_argument('--raw-camera', action='store_true', help='Receive Image as serialized bytes in the isolated diagnostic')
    parser.add_argument('--exclude-camera-image', action='store_true',
                        help='Timing diagnostic: do not subscribe to or forward Image routes')
    args = parser.parse_args()
    if args.raw_camera and not args.isolate_camera:
        parser.error('--raw-camera requires --isolate-camera')
    if args.exclude_camera_image and args.isolate_camera:
        parser.error('--exclude-camera-image and --isolate-camera are mutually exclusive')
    config = json.loads(args.routes.read_text())
    if config["tcp_domain"] == config["local_domain"]:
        raise ValueError("Bridge domains must differ")
    if args.seconds <= 0:
        parser.error("--seconds must be positive")
    report = {"status": "starting", "process_id": os.getpid(), "commands_enabled": args.enable_commands,
              'start_ticks': parse_stat(Path(f'/proc/{os.getpid()}/stat').read_text())['start_ticks'],
              "tcp_domain": config["tcp_domain"], "local_domain": config["local_domain"],
              "forwarded": {}, "canary_received_in_tcp_domain": False,
              "scope": "Transport adapter only; Windows command consumption and fault routing unvalidated"}
    contexts, nodes, executors = [], [], []
    retained = []
    destination_publishers = {}
    stopped = False
    trace = TraceWriter(args.output.parent / 'bridge-timestamps.jsonl', 'bridge_tcp_to_local')
    camera = None
    publish_workers = []
    delivery_lock = Lock()
    report['camera_isolation_enabled'] = args.isolate_camera
    report['max_main_loop_gap_seconds'] = 0
    report['camera_input_mode'] = 'raw_serialized_bytes' if args.raw_camera else 'typed_message'
    report['max_camera_serialization_seconds'] = None if args.raw_camera else 0
    report['max_camera_enqueue_callback_seconds'] = 0
    report['camera_received_count'] = 0
    report['camera_received_payload_bytes'] = 0
    report['excluded_routes'] = []

    def stop(*_):
        nonlocal stopped
        stopped = True

    def save():
        if camera:
            state = camera.snapshot()
            report['camera_isolation'] = state
            report['forwarded'].update(state['worker'].get('forwarded', {}))
        trace.flush()
        report['timestamp_trace'] = trace.status()
        report["updated_monotonic"] = time.monotonic()
        temporary = args.output.with_suffix(".tmp")
        temporary.write_text(json.dumps(report, indent=2), encoding="utf-8")
        temporary.replace(args.output)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        # Resolve every observed schema before exposing routes. Missing message packages fail early.
        resolved = []
        seen = set()
        local_names = set()
        for route in config["routes"]:
            if route["topic"] in seen or route["direction"] not in ("to_local", "to_simulator"):
                raise ValueError("Duplicate topic or invalid bridge direction: " + route["topic"])
            local_topic = route.get("local_topic", route["topic"])
            if local_topic != route["topic"]:
                # Relay wiring: the local publication moves to a relay-input name. Only
                # simulator-to-local sensor routes may be renamed; commands keep one name.
                if route["direction"] != "to_local" or route["type"] == "sensor_msgs/msg/Image":
                    raise ValueError("local_topic is only supported for non-image to_local routes: " + route["topic"])
            if local_topic in local_names:
                raise ValueError("Duplicate local publication topic: " + local_topic)
            local_names.add(local_topic)
            seen.add(route["topic"])
            resolved.append((route, get_message(route["type"])))
        if args.isolate_camera:
            image_routes = [route for route, _ in resolved
                            if route['direction'] == 'to_local' and route['type'] == 'sensor_msgs/msg/Image']
            if not image_routes:
                raise ValueError('Camera isolation requires an allowlisted downstream Image route')
            camera = CameraProcess(image_routes, config['local_domain'], os.environ['CYCLONEDDS_URI'],
                                   args.output.parent / 'camera-worker.json')
            camera.wait_ready()
        for domain, name in ((config["tcp_domain"], "driveguard_bridge_tcp"),
                             (config["local_domain"], "driveguard_bridge_local")):
            context = Context()
            contexts.append(context)
            context.init(args=[], domain_id=domain)
            node = Node(name, context=context, enable_rosout=False, start_parameter_services=False)
            nodes.append(node)
            executor = SingleThreadedExecutor(context=context)
            executor.add_node(node)
            executors.append(executor)

        def record_delivery(topic, message, payload, received, start, returned):
            with delivery_lock:
                if payload is not None:
                    stamp = message.clock if topic == '/clock' else message.header.stamp
                    trace.record(topic, stamp.sec * 1000000000 + stamp.nanosec,
                                 '' if topic == '/clock' else message.header.frame_id,
                                 payload, received, start, returned)
                value = report["forwarded"][topic]
                value["count"] += 1
                value["max_publish_call_seconds"] = max(value["max_publish_call_seconds"], returned - start)
                value["last_forwarded_monotonic"] = returned

        def route_message(topic, publisher, message):
            received = time.monotonic()
            payload = serialize_message(message) if topic in TOPICS else None
            start = time.monotonic()
            publisher.publish(message)
            record_delivery(topic, message, payload, received, start, time.monotonic())

        for route, message_type in resolved:
            if route["direction"] == "to_simulator" and not args.enable_commands:
                continue
            if (args.exclude_camera_image and route['direction'] == 'to_local'
                    and route['type'] == 'sensor_msgs/msg/Image'):
                report['excluded_routes'].append(route['topic'])
                continue
            source, destination = (nodes[0], nodes[1]) if route["direction"] == "to_local" else (nodes[1], nodes[0])
            # Both the pinned Autoware vehicle_cmd_gate publishers and AWSIM command
            # subscribers are TRANSIENT_LOCAL. VOLATILE here discovers neither side.
            durability = (DurabilityPolicy.TRANSIENT_LOCAL
                          if route["direction"] == "to_simulator" else DurabilityPolicy.VOLATILE)
            qos = QoSProfile(depth=route["depth"], durability=durability,
                             reliability=ReliabilityPolicy.RELIABLE if route["reliable"] else ReliabilityPolicy.BEST_EFFORT)
            if camera and route['direction'] == 'to_local' and route['type'] == 'sensor_msgs/msg/Image':
                def enqueue_image(message, topic=route['topic']):
                    started = time.monotonic()
                    payload = camera_payload(message, args.raw_camera, serialize_message)
                    if not args.raw_camera:
                        report['max_camera_serialization_seconds'] = max(
                            report['max_camera_serialization_seconds'], time.monotonic() - started)
                    report['camera_received_count'] += 1
                    report['camera_received_payload_bytes'] += len(payload)
                    camera.submit(topic, payload)
                    report['max_camera_enqueue_callback_seconds'] = max(
                        report['max_camera_enqueue_callback_seconds'], time.monotonic() - started)
                retained.append(source.create_subscription(message_type, route['topic'], enqueue_image, qos,
                                                            raw=args.raw_camera))
                continue
            publication_topic = route.get("local_topic", route["topic"]) if route["direction"] == "to_local" else route["topic"]
            if publication_topic != route["topic"]:
                report.setdefault("local_topic_remaps", {})[route["topic"]] = publication_topic
            publisher = destination.create_publisher(message_type, publication_topic, qos)
            destination_publishers[publication_topic] = publisher
            report["forwarded"][route["topic"]] = {"count": 0, "max_publish_call_seconds": 0}
            if route["direction"] == "to_local":
                large_payload = route["type"] in ("sensor_msgs/msg/PointCloud2", "sensor_msgs/msg/Image")
                capacity = min(max(route["depth"], 2 if large_payload else 32), 8 if large_payload else 256)
                worker = BoundedPublishWorker(
                    route["topic"],
                    lambda item, pub=publisher: pub.publish(item[0]),
                    lambda item, started, returned, topic=route["topic"]: record_delivery(
                        topic, item[0], item[1], item[2], started, returned),
                    capacity,
                )
                publish_workers.append(worker)

                def enqueue(message, route_topic=route["topic"], route_worker=worker):
                    payload = serialize_message(message) if route_topic in TOPICS else None
                    route_worker.submit((message, payload, time.monotonic()))

                subscriber = source.create_subscription(message_type, route["topic"], enqueue, qos)
            else:
                subscriber = source.create_subscription(
                    message_type, route["topic"],
                    lambda message, topic=route["topic"], pub=publisher: route_message(topic, pub, message), qos)
            retained.extend((publisher, subscriber))
        if args.probe_token:
            # Harmless canary tests reverse domain forwarding; never publishes vehicle commands.
            topic = "/driveguard/transport_probe"
            report["forwarded"][topic] = {"count": 0, "max_publish_call_seconds": 0}
            publisher = nodes[0].create_publisher(String, topic, 1)
            retained.append(nodes[1].create_subscription(
                String, topic, lambda message: route_message(topic, publisher, message), 1))

            def confirm(message):
                if message.data == args.probe_token:
                    report["canary_received_in_tcp_domain"] = True

            retained.append(nodes[0].create_subscription(String, topic, confirm, 1))
            retained.append(publisher)
        report["status"] = "running"
        report["resolved_types"] = {route["topic"]: route["type"] for route, _ in resolved}
        report["resolved_fields"] = {route["topic"]: message_type.get_fields_and_field_types()
                                     for route, message_type in resolved}
        report["effective_domains"] = [context.get_domain_id() for context in contexts]
        save()
        print("BRIDGE READY: TCP 42 <-> UDP 43; commands " + ("enabled" if args.enable_commands else "disabled"), flush=True)
        deadline = time.monotonic() + args.seconds
        next_report = 0
        last_loop = time.monotonic()
        while not stopped and time.monotonic() < deadline:
            now = time.monotonic()
            report['max_main_loop_gap_seconds'] = max(report['max_main_loop_gap_seconds'], now - last_loop)
            last_loop = now
            if camera and not camera.process.is_alive():
                raise RuntimeError('Camera publication process exited unexpectedly: ' + str(camera.snapshot()))
            report['publish_workers'] = {worker.topic: worker.snapshot() for worker in publish_workers}
            failed_workers = {topic: state for topic, state in report['publish_workers'].items()
                              if state['error'] or state['overflow']}
            if failed_workers:
                raise RuntimeError('Bounded publication worker failed or overflowed: ' + json.dumps(failed_workers))
            for executor in executors:
                executor.spin_once(timeout_sec=0.001)
            if time.monotonic() >= next_report:
                report["matched_destination_readers"] = {
                    topic: publisher.get_subscription_count() for topic, publisher in destination_publishers.items()}
                save()
                print("BRIDGE COUNTS: " + json.dumps({k: v["count"] for k, v in report["forwarded"].items()}), flush=True)
                if camera:
                    print('CAMERA ISOLATION: ' + json.dumps(report['camera_isolation']), flush=True)
                next_report = time.monotonic() + 5
        if camera:
            camera.close(observe=5)
            if (camera.grace_exceeded or camera.forced or camera.process.is_alive() or camera.process.exitcode != 0
                    or camera.exit_observation.get('thread_alive', False)
                    or camera.snapshot()['worker'].get('status') != 'stopped'):
                raise RuntimeError('Camera process exceeded shutdown acceptance or failed teardown; diagnostic incomplete')
        worker_states = {worker.topic: worker.close() for worker in publish_workers}
        report['publish_workers'] = worker_states
        incomplete_workers = {topic: state for topic, state in worker_states.items()
                              if state['thread_alive'] or state['pending'] or state['error'] or state['overflow']}
        if incomplete_workers:
            raise RuntimeError('Bounded publication worker did not drain cleanly: ' + json.dumps(incomplete_workers))
        report["status"] = "stopped"
        return 0
    except Exception as error:
        report.update(status="failed", error=str(error))
        raise
    finally:
        if camera:
            camera.close(observe=5)
        for worker in publish_workers:
            worker.close()
        report['publish_workers'] = {worker.topic: worker.snapshot() for worker in publish_workers}
        trace.close()
        for executor in executors:
            executor.shutdown(timeout_sec=2)
        for node in nodes:
            node.destroy_node()
        for context in contexts:
            context.try_shutdown()
        save()


if __name__ == "__main__":
    raise SystemExit(main())
