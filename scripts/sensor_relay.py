"""Byte-identical pass-through sensor relay for the P1-07 no-bypass gate.

Run inside the pinned container on the local Autoware domain. Each inventory
target is received on its relay-input topic as serialized bytes and republished
unchanged on the original topic name with the inventory QoS. This is not a
fault injector; it defines no drop, delay or mutation behavior.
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

from bounded_publish_worker import BoundedPublishWorker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--domain", required=True, type=int,
                        help="Local Autoware DDS domain; must match the bridge local_domain")
    parser.add_argument("--seconds", type=int, default=180)
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error("--seconds must be positive")
    inventory = json.loads(args.inventory.read_text())
    targets = inventory["targets"]
    if not targets:
        raise ValueError("Relay inventory has no targets")
    node_name = inventory["relay_node"].lstrip("/")
    report = {"status": "starting", "process_id": os.getpid(), "domain": args.domain,
              "inventory_version": inventory["inventory_version"], "node": inventory["relay_node"],
              "forwarded": {}, "max_main_loop_gap_seconds": 0,
              "scope": "Pass-through only; byte-identical republication; no fault behavior"}
    stopped = False
    lock = Lock()
    workers = []
    retained = []
    publishers = {}

    def stop(*_):
        nonlocal stopped
        stopped = True

    def save():
        report["updated_monotonic"] = time.monotonic()
        temporary = args.output.with_suffix(".tmp")
        temporary.write_text(json.dumps(report, indent=2), encoding="utf-8")
        temporary.replace(args.output)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    context = Context()
    try:
        context.init(args=[], domain_id=args.domain)
        node = Node(node_name, context=context, enable_rosout=False, start_parameter_services=False)
        executor = SingleThreadedExecutor(context=context)
        executor.add_node(node)
        seen = set()
        for target in targets:
            topic, relay_input = target["topic"], target["relay_input"]
            if topic == relay_input or relay_input in seen or topic in seen:
                raise ValueError("Relay input must be a distinct unique topic: " + topic)
            seen.update((topic, relay_input))
            message_type = get_message(target["type"])
            qos = QoSProfile(depth=target["depth"], durability=DurabilityPolicy.VOLATILE,
                             reliability=ReliabilityPolicy.RELIABLE if target["reliable"]
                             else ReliabilityPolicy.BEST_EFFORT)
            publisher = node.create_publisher(message_type, topic, qos)
            publishers[topic] = (publisher, relay_input)
            report["forwarded"][topic] = {"count": 0, "max_relay_seconds": 0, "bytes": 0}

            def delivered(item, started, returned, route_topic=topic):
                with lock:
                    value = report["forwarded"][route_topic]
                    value["count"] += 1
                    value["bytes"] += len(item[0])
                    value["max_relay_seconds"] = max(value["max_relay_seconds"], returned - item[1])
                    value["last_forwarded_monotonic"] = returned

            large = target["type"] == "sensor_msgs/msg/PointCloud2"
            capacity = min(max(target["depth"], 2 if large else 32), 8 if large else 256)
            worker = BoundedPublishWorker(topic, lambda item, pub=publisher: pub.publish(item[0]),
                                          delivered, capacity)
            workers.append(worker)

            def enqueue(payload, route_worker=worker):
                route_worker.submit((payload, time.monotonic()))

            # Serialized-bytes subscription and publication keep the payload byte-identical.
            retained.append(node.create_subscription(message_type, relay_input, enqueue, qos, raw=True))
        report["status"] = "running"
        report["targets"] = {target["topic"]: target["relay_input"] for target in targets}
        save()
        print("RELAY READY: " + str(len(targets)) + " pass-through targets on domain " + str(args.domain), flush=True)
        deadline = time.monotonic() + args.seconds
        next_report = 0
        last_loop = time.monotonic()
        while not stopped and time.monotonic() < deadline:
            now = time.monotonic()
            report["max_main_loop_gap_seconds"] = max(report["max_main_loop_gap_seconds"], now - last_loop)
            last_loop = now
            report["workers"] = {worker.topic: worker.snapshot() for worker in workers}
            failed = {topic: state for topic, state in report["workers"].items()
                      if state["error"] or state["overflow"]}
            if failed:
                raise RuntimeError("Relay worker failed or overflowed: " + json.dumps(failed))
            executor.spin_once(timeout_sec=0.001)
            if time.monotonic() >= next_report:
                report["matched_output_readers"] = {
                    topic: publisher.get_subscription_count() for topic, (publisher, _) in publishers.items()}
                report["input_publisher_counts"] = {
                    relay_input: node.count_publishers(relay_input) for _, (_, relay_input) in publishers.items()}
                save()
                print("RELAY COUNTS: " + json.dumps({k: v["count"] for k, v in report["forwarded"].items()}),
                      flush=True)
                next_report = time.monotonic() + 5
        states = {worker.topic: worker.close() for worker in workers}
        report["workers"] = states
        incomplete = {topic: state for topic, state in states.items()
                      if state["thread_alive"] or state["pending"] or state["error"] or state["overflow"]}
        if incomplete:
            raise RuntimeError("Relay worker did not drain cleanly: " + json.dumps(incomplete))
        report["status"] = "stopped"
        return 0
    except Exception as error:
        report.update(status="failed", error=str(error))
        raise
    finally:
        for worker in workers:
            worker.close()
        if report["status"] not in ("stopped", "failed"):
            report["status"] = "failed"
        save()
        context.try_shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
