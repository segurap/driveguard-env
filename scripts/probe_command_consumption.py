"""Prove one harmless hazard-light command is consumed; never command vehicle motion."""

import argparse
import json
from pathlib import Path
import time

import rclpy
from autoware_vehicle_msgs.msg import HazardLightsCommand, HazardLightsReport, VelocityReport
from rosgraph_msgs.msg import Clock
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seconds", type=int, default=45)
    args = parser.parse_args()
    if not 20 <= args.seconds <= 90:
        parser.error("--seconds must be 20..90")

    report = {
        "status": "starting", "scope": "Hazard lights only; no motion, gear, emergency, route or engagement command",
        "commands_published": {"disable_before": 0, "enable": 0, "disable_after": 0},
        "status_samples": 0, "velocity_samples": 0, "max_abs_longitudinal_velocity_mps": 0.0,
        "max_abs_lateral_velocity_mps": 0.0, "route_requested": False, "engage_requested": False,
    }
    node = None
    try:
        rclpy.init()
        node = rclpy.create_node("driveguard_hazard_consumption_probe")
        reliable = QoSProfile(depth=10, reliability=ReliabilityPolicy.RELIABLE)
        command_qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                                 durability=DurabilityPolicy.TRANSIENT_LOCAL)
        latest = {"clock": None, "hazard": None}

        def clock_callback(message):
            latest["clock"] = message.clock

        def hazard_callback(message):
            latest["hazard"] = message.report
            report["status_samples"] += 1
            report["last_status_report"] = message.report

        def velocity_callback(message):
            report["velocity_samples"] += 1
            report["max_abs_longitudinal_velocity_mps"] = max(
                report["max_abs_longitudinal_velocity_mps"], abs(message.longitudinal_velocity))
            report["max_abs_lateral_velocity_mps"] = max(
                report["max_abs_lateral_velocity_mps"], abs(message.lateral_velocity))

        _subscriptions = [
            node.create_subscription(Clock, "/clock", clock_callback, 10),
            node.create_subscription(HazardLightsReport, "/vehicle/status/hazard_lights_status",
                                     hazard_callback, reliable),
            node.create_subscription(VelocityReport, "/vehicle/status/velocity_status",
                                     velocity_callback, reliable),
        ]
        publisher = node.create_publisher(
            HazardLightsCommand, "/control/command/hazard_lights_cmd", command_qos)

        def write():
            temporary = args.output.with_suffix(".tmp")
            temporary.write_text(json.dumps(report, indent=2), encoding="utf-8")
            temporary.replace(args.output)

        def request(label, command, expected, timeout):
            deadline = time.monotonic() + timeout
            next_publish = 0.0
            while time.monotonic() < deadline:
                rclpy.spin_once(node, timeout_sec=0.05)
                now = time.monotonic()
                if latest["clock"] is not None and now >= next_publish:
                    message = HazardLightsCommand()
                    message.stamp = latest["clock"]
                    message.command = command
                    publisher.publish(message)
                    report["commands_published"][label] += 1
                    next_publish = now + 0.1
                if report["commands_published"][label] and latest["hazard"] == expected:
                    report[label + "_observed"] = True
                    write()
                    return
            raise RuntimeError(label + " status acknowledgement not observed")

        report["status"] = "establishing_disabled"
        write()
        request("disable_before", HazardLightsCommand.DISABLE, HazardLightsReport.DISABLE, args.seconds / 3)
        report["status"] = "requesting_enabled"
        request("enable", HazardLightsCommand.ENABLE, HazardLightsReport.ENABLE, args.seconds / 3)
        report["status"] = "restoring_disabled"
        request("disable_after", HazardLightsCommand.DISABLE, HazardLightsReport.DISABLE, args.seconds / 3)
        if report["velocity_samples"] < 3:
            raise RuntimeError("insufficient velocity-status evidence")
        if max(report["max_abs_longitudinal_velocity_mps"], report["max_abs_lateral_velocity_mps"]) > 0.05:
            raise RuntimeError("vehicle moved during hazard-light diagnostic")
        report["status"] = "passed"
        report["consumption_proved"] = True
        write()
        print("COMMAND CONSUMPTION: hazard disable -> enable -> disable observed; vehicle stationary", flush=True)
        return 0
    except Exception as error:
        report.update(status="failed", error=str(error), consumption_proved=False)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("COMMAND CONSUMPTION FAILED: " + str(error), flush=True)
        return 1
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
