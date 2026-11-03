"""Collect read-only Phase 1 evidence; never starts or configures the simulator."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess


def capture(command: list[str], timeout: float) -> dict:
    try:
        result = subprocess.run(command, capture_output=True, timeout=timeout, check=False)
        # wsl.exe emits UTF-16 even when its output is redirected.
        def decode(data: bytes) -> str:
            return data.decode("utf-16-le" if b"\x00" in data else "utf-8", errors="replace")

        return {"command": command, "status": "ok" if result.returncode == 0 else "error",
                "returncode": result.returncode, "stdout": decode(result.stdout),
                "stderr": decode(result.stderr)}
    except FileNotFoundError:
        return {"command": command, "status": "missing"}
    except subprocess.TimeoutExpired:
        return {"command": command, "status": "timeout", "timeout_s": timeout}
    except OSError as error:
        return {"command": command, "status": "error", "error": str(error)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["host", "runtime"])
    parser.add_argument("--output", type=Path, required=True, help="New evidence directory; never overwrites")
    parser.add_argument("--topic", action="append", default=[], help="Runtime topic to inspect; repeatable")
    parser.add_argument("--service", action="append", default=[], help="Runtime service to inspect; repeatable")
    parser.add_argument("--timeout", type=float, default=15, help="Maximum seconds per command")
    args = parser.parse_args()
    if not 0 < args.timeout <= 120:
        parser.error("--timeout must be greater than 0 and at most 120")
    for name in args.topic + args.service:
        if not name.startswith("/"):
            parser.error("topic/service names must start with /")
    if args.mode == "host" and (args.topic or args.service):
        parser.error("--topic and --service require runtime mode")
    if args.output.exists():
        parser.error("output already exists; choose a new evidence directory")
    args.output.mkdir(parents=True)
    root = Path(__file__).resolve().parents[1]
    commands = [["git", "-C", str(root), "rev-parse", "HEAD"],
                ["git", "-C", str(root), "status", "--short"]]
    metadata = {"captured_at_utc": datetime.now(timezone.utc).isoformat(),
                "mode": args.mode, "platform": platform.platform(),
                "machine": platform.machine(), "python": platform.python_version(),
                "disk_free_bytes": shutil.disk_usage(args.output).free}
    if args.mode == "host":
        commands += [["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
                     ["docker", "version"], ["docker", "compose", "version"],
                     ["docker", "info", "--format", "{{json .}}"]]
        if os.name == "nt":
            commands += [["wsl", "--list", "--verbose"],
                         ["powershell", "-NoProfile", "-Command",
                          "Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,TotalVisibleMemorySize | ConvertTo-Json"]]
        else:
            commands += [["cat", "/etc/os-release"], ["free", "-b"], ["df", "-B1", "."],
                         ["ip", "link", "show", "lo"],
                         ["sysctl", "net.core.rmem_max", "net.ipv4.ipfrag_time", "net.ipv4.ipfrag_high_thresh"],
                         ["xdpyinfo"]]
    else:
        metadata["ros_environment"] = {key: os.environ.get(key) for key in
                                       ("ROS_DISTRO", "ROS_DOMAIN_ID", "RMW_IMPLEMENTATION", "CYCLONEDDS_URI")}
        commands += [["ros2", "node", "list"], ["ros2", "topic", "list", "-t"],
                     ["ros2", "service", "list", "-t"], ["ros2", "action", "list", "-t"],
                     ["ros2", "param", "dump", "/awsim"]]
        for topic in args.topic:
            commands += [["ros2", "topic", "info", topic, "--verbose"]]
        for service in args.service:
            commands += [["ros2", "service", "type", service]]
    # Keep all failures in the manifest: missing tools or a stopped runtime are evidence.
    results = []
    for command in commands:
        print("Collecting:", " ".join(command), flush=True)
        result = capture(command, args.timeout)
        results.append(result)
        print(" ", result["status"], flush=True)
    metadata["commands"] = results
    metadata["qualification"] = "unreviewed; command success alone does not qualify the host or baseline"
    for name in ("pins.env", "autoware.lock.repos"):
        if (root / name).is_file():
            shutil.copyfile(root / name, args.output / name)
    (args.output / "manifest.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    failed = sum(result["status"] != "ok" for result in results)
    print(f"Saved {args.output / 'manifest.json'}; {failed} unavailable/failed checks. Review before qualification.")


if __name__ == "__main__":
    main()
