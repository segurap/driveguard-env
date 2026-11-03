"""One terminal entry point for the implemented Windows/WSL DriveGuard setup.

This is a setup orchestrator, not Python package installation metadata.
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import venv


ROOT = Path(__file__).resolve().parent
STAGES = {
    "prerequisites": "Check Windows, Python, Git, PowerShell and Ubuntu WSL",
    "python": "Create .venv and install pinned development dependencies",
    "checks": "Run offline lint, tests and installed-wheel verification",
    "unity": "Check the selected Unity Editor; install Hub if needed",
    "source": "Prepare pinned AWSIM source",
    "map": "Download/resume and checksum-verify Shinjuku",
    "wsl-tools": "Check/install Docker and NVIDIA container tooling in WSL",
    "linux-build": "Build the pinned Autoware development image",
    "windows-build": "Import map, configure URP and build Windows AWSIM",
    "startup": "Check GPU/RGL/ROS startup for 60 seconds, then stop player",
    "dds": "Verify Windows-to-WSL clock/LiDAR over localhost TCP (firewall unchanged)",
    "dds-sustained": "Observe clock/LiDAR for 120 seconds; check stalls and backward clock steps",
    "autoware-bridge": "Check TCP-to-UDP bridge with two receiver processes; no vehicle commands",
    "autoware-transport-sustained": "Full-window TCP/UDP transport observation without Autoware or vehicle commands",
    "autoware-startup": "Bounded Autoware startup/resource observation; no route or engagement",
    "autoware-camera-isolation": "Experimental loaded startup with isolated image publication and counted queue drops",
    "autoware-camera-raw": "Experimental loaded startup with raw serialized image callbacks and isolated publication",
    "autoware-timing": "P1-06 timing A/B without image payload or command forwarding; no route or engagement",
    "command-consumption": "P1-06 hazard-light command/status proof; no motion, route or engagement",
    "engagement-readiness": "P1-06 passive post-route mode/trajectory/command-reader gate; never engage",
    "controlled-engagement": "P1-06 abort-first simulator autonomous transition; mandatory STOP fallback",
    "emergency-stop-validation": "P1-06 bounded motion probe that must exercise and confirm emergency braking",
    "route-completion": "P1-06 guarded 13.37 m route completion; independent truth and mandatory STOP",
    "relay-passthrough": "P1-07 pass-through sensor relay with endpoint no-bypass verification; no route or engagement",
    "autoware-diagnostics": "Kernel/sensor evidence and isolated sensor-overlay preparation; no stack launch",
    "platform-diagnostics": "Export Windows GPU/resource events and retained WSL kernel logs for a selected run",
    "camera-worker-lifecycle": "CPU-only ROS teardown check: idle, tiny image and large frame; no simulation",
    "truth-candidates": "P1-05: visible receive-only simulator pose/velocity capture; no Autoware or scoring",
    "truth-build": "P1-05: compile a separate Windows player with experimental independent truth exporter",
    "truth-capture": "P1-05: receive independent exporter heartbeats from the separate player; not scoring qualification",
    "truth-qualification": "P1-05: opt-in isolated ego physics/contact/reset fixture and evidence review",
}
DEFAULT_EDITOR = r"C:\Program Files\Unity\Hub\Editor\6000.6.7f1\Editor\Unity.exe"


def utc():
    return datetime.now(timezone.utc).isoformat()


def console_safe(text, encoding=None):
    """Return text that the active Windows console can encode without aborting setup."""
    encoding = encoding or sys.stdout.encoding or 'utf-8'
    return text.encode(encoding, errors='replace').decode(encoding)


class Progress:
    """Stage counts are measured; animation only means the task is still running."""

    def __init__(self, directory, total):
        self.directory = directory
        self.total = total
        self.completed = 0
        self.stage = "starting"
        self.command = ""
        self.last_output = ""
        self.last_output_at = time.monotonic()
        self.started = time.monotonic()
        self.status = "running"
        self.lock = threading.Lock()
        self.stopped = threading.Event()
        self.thread = None
        self.tty = sys.stderr.isatty()
        self.width = 0
        self.progress_file_error = None

    @staticmethod
    def line(snapshot):
        total = snapshot["total_stages"]
        done = snapshot["completed_stages"]
        filled = 20 * done // max(total, 1)
        bar = "#" * filled + "-" * (20 - filled)
        seconds = int(snapshot["elapsed_seconds"])
        quiet = int(snapshot["seconds_since_output"])
        frame = "|/-\\"[seconds % 4] if snapshot["status"] == "running" else " "
        return (f"{frame} [{bar}] {done}/{total} stages | {snapshot['stage']} | "
                f"{seconds // 60:02d}:{seconds % 60:02d} | output {quiet}s ago | {snapshot['status']}")

    def snapshot(self):
        return {
            "updated_utc": utc(), "process_id": os.getpid(), "status": self.status,
            "stage": self.stage, "completed_stages": self.completed, "total_stages": self.total,
            "description": STAGES.get(self.stage, self.stage),
            "elapsed_seconds": round(time.monotonic() - self.started, 1),
            "seconds_since_output": round(time.monotonic() - self.last_output_at, 1),
            "command": self.command, "last_output": self.last_output,
            "run_directory": str(self.directory),
            "progress_file_error": self.progress_file_error,
        }

    def clear(self):
        if self.tty and self.width:
            sys.stderr.write("\r" + " " * self.width + "\r")
            sys.stderr.flush()
            self.width = 0

    def render(self, snapshot):
        line = self.line(snapshot)
        if snapshot.get('progress_file_error'):
            line += ' | progress file unavailable; retrying'
        if self.tty:
            self.clear()
            line = line[:max(20, shutil.get_terminal_size().columns - 1)]
            sys.stderr.write("\r" + line)
            sys.stderr.flush()
            self.width = len(line)
        else:
            print("PROGRESS " + line, file=sys.stderr, flush=True)

    def write(self, text):
        with self.lock:
            self.clear()
            safe_text = console_safe(text)
            print(safe_text, end="", flush=True)
            self.last_output = safe_text.strip()[-220:]
            if safe_text.lstrip().startswith("COMMAND: "):
                self.command = safe_text.strip().removeprefix("COMMAND: ")
            self.last_output_at = time.monotonic()

    def publish_progress(self, snapshot):
        """Keep console progress alive when Windows temporarily locks the JSON file."""
        temporary = self.directory / 'progress.json.tmp'
        try:
            snapshot['progress_file_error'] = None
            temporary.write_text(json.dumps(snapshot, indent=2), encoding='utf-8')
            temporary.replace(self.directory / 'progress.json')
        except OSError as error:
            self.progress_file_error = str(error)
            snapshot['progress_file_error'] = self.progress_file_error
            return False
        self.progress_file_error = None
        return True

    def heartbeat(self):
        tick = 0
        while True:
            with self.lock:
                snapshot = self.snapshot()
                self.publish_progress(snapshot)
                if self.tty or tick % 15 == 0 or self.stopped.is_set():
                    self.render(snapshot)
            if self.stopped.wait(1):
                with self.lock:
                    snapshot = self.snapshot()
                    self.publish_progress(snapshot)
                    self.render(snapshot)
                    self.clear()
                break
            tick += 1

    def start(self):
        self.thread = threading.Thread(target=self.heartbeat, daemon=True)
        self.thread.start()

    def finish(self, status):
        with self.lock:
            self.status = status
        self.stopped.set()
        self.thread.join()
        if self.tty:
            print(self.line(self.snapshot()), file=sys.stderr, flush=True)


def watch():
    """Follow setup started by this agent or another terminal, without starting work."""
    print("Watching DriveGuard setup. Leave this VS Code terminal open; Ctrl+C stops watching.")
    print("The bar counts completed stages, not elapsed work within a build.")
    previous = None
    last_print = 0
    width = 0
    try:
        while True:
            try:
                latest = json.loads((ROOT / "artifacts/setup/latest.json").read_text(encoding="utf-8"))
                snapshot = json.loads((Path(latest["run_directory"]) / "progress.json").read_text(encoding="utf-8"))
                age = time.time() - datetime.fromisoformat(snapshot["updated_utc"]).timestamp()
                if age > 10 and snapshot["status"] == "running":
                    snapshot["status"] = f"heartbeat stale ({int(age)}s); check console.log"
                detail = snapshot["command"] or snapshot["last_output"]
                key = (snapshot["run_directory"], snapshot["stage"], snapshot["status"], detail)
                if key != previous:
                    if sys.stdout.isatty():
                        print("\r" + " " * width + "\r", end="")
                    label = "Working on" if snapshot["status"] == "running" else "Last stage"
                    print(f"\n{label}: {snapshot['description']}\n{detail}\nLogs: {snapshot['run_directory']}", flush=True)
                    previous = key
                line = Progress.line(snapshot)
            except (OSError, ValueError, KeyError):
                line = "Waiting for python setup.py to start..."
            if sys.stdout.isatty():
                line = line[:max(20, shutil.get_terminal_size().columns - 1)]
                print("\r" + " " * width + "\r" + line, end="", flush=True)
                width = len(line)
            elif time.monotonic() - last_print >= 15:
                print(line, flush=True)
                last_print = time.monotonic()
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopped watching. Setup execution is unaffected.")
        return 0


class Setup:
    def __init__(self, args, directory):
        self.args = args
        self.directory = directory
        self.python = ROOT / ".venv/Scripts/python.exe"
        self.state = {"started_utc": utc(), "status": "running", "stages": {}}
        self.progress = None

    def save(self):
        temporary = self.directory / "state.json.tmp"
        temporary.write_text(json.dumps(self.state, indent=2), encoding="utf-8")
        temporary.replace(self.directory / "state.json")

    def inform(self, message):
        if self.progress:
            self.progress.write(message + "\n")
        else:
            print(message, flush=True)

    def run(self, command, *, check=True, capture=False):
        command = list(map(str, command))
        command_text = subprocess.list2cmdline(command)
        if self.progress:
            with self.progress.lock:
                self.progress.command = command_text
            self.progress.write("\nCOMMAND: " + command_text + "\n")
        else:
            print("\nCOMMAND: " + command_text, flush=True)
        output = []
        with (self.directory / "console.log").open("a", encoding="utf-8") as log:
            log.write("\nCOMMAND: " + subprocess.list2cmdline(command) + "\n")
            with subprocess.Popen(
                command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
            ) as process:
                try:
                    for line in process.stdout:
                        if self.progress:
                            self.progress.write(line)
                        else:
                            print(line, end="", flush=True)
                        log.write(line)
                        log.flush()
                        if capture:
                            output.append(line)
                    code = process.wait()
                except KeyboardInterrupt:
                    if process.poll() is None:
                        message = "\nInterrupt received; waiting up to 50 seconds for owned-process cleanup.\n"
                        if self.progress:
                            self.progress.write(message)
                            with self.progress.lock:
                                self.progress.status = "stopping"
                        else:
                            print(message, flush=True)
                        try:
                            process.wait(timeout=50)
                        except (subprocess.TimeoutExpired, KeyboardInterrupt):
                            subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"], check=False)
                    raise
        if check and code:
            raise RuntimeError(f"Command exited {code}; see console.log")
        return code, "".join(output)

    def powershell(self, script, *arguments):
        return self.run(["powershell.exe", "-NoProfile", "-File", ROOT / "host" / script, *arguments])

    def wsl(self, *arguments, check=True, capture=False):
        return self.run(["wsl.exe", "-d", self.args.distro, "-u", "root", "--exec", *arguments],
                        check=check, capture=capture)

    def wsl_script(self, name):
        _, path = self.wsl("wslpath", "-a", (ROOT / "host" / name).as_posix(), capture=True)
        self.wsl("bash", path.strip())

    def prerequisites(self):
        if os.name != "nt":
            raise RuntimeError("Run this Windows/WSL setup from VS Code PowerShell on Windows.")
        if sys.version_info < (3, 10):
            raise RuntimeError("Python 3.10 or newer is required.")
        missing = [name for name in ("git", "powershell.exe", "wsl.exe") if not shutil.which(name)]
        if missing:
            raise RuntimeError("Install prerequisite commands first: " + ", ".join(missing))
        self.run(["git", "--version"])
        self.run(["git", "lfs", "version"])
        self.wsl("bash", "-c", 'source /etc/os-release; test "$ID" = ubuntu && test "$VERSION_ID" = 22.04')

    def python_setup(self):
        if not self.python.exists():
            venv.EnvBuilder(with_pip=True).create(ROOT / ".venv")
        self.run([self.python, "-m", "pip", "install", "-r", ROOT / "requirements-dev.txt"])

    def unity(self):
        if Path(self.args.editor).is_file():
            self.inform("Editor found. License entitlement will be checked by the actual Unity build.")
            return
        hub = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Unity Hub/Unity Hub.exe"
        # Store-installed Hub may not use the conventional directory.
        code, output = self.run(["powershell.exe", "-NoProfile", "-Command",
                                 "Get-AppxPackage -Name '*UnityHub*' | Select-Object -ExpandProperty Name"],
                                check=False, capture=True)
        if not hub.exists() and not (code == 0 and output.strip()):
            if not shutil.which("winget"):
                raise RuntimeError("Install Unity Hub, then Editor 6000.6.7f1, or supply --editor.")
            self.run(["winget", "install", "--id", "Unity.UnityHub", "--exact", "--source", "winget"])
        raise RuntimeError("Manual prerequisite: sign into Unity Hub, activate your license and install "
                           "Editor 6000.6.7f1. Then resume with --from-stage unity. Do not share credentials.")

    def wsl_tools(self):
        docker, runtime = self.wsl("docker", "info", "--format", "{{json .Runtimes}}", check=False, capture=True)
        compose, _ = self.wsl("docker", "compose", "version", check=False)
        if docker == compose == 0 and '"nvidia"' in runtime:
            self.inform("Docker, Compose and NVIDIA runtime already available; installation skipped.")
        else:
            self.wsl_script("setup-wsl.sh")

    def build_manifest(self):
        if self.args.build_manifest:
            candidates = [Path(self.args.build_manifest).resolve()]
        else:
            candidates = sorted((ROOT / "artifacts/phase1").glob("windows-build-*/build-manifest.json"), reverse=True)
        for path in candidates:
            manifest = json.loads(path.read_text(encoding="utf-8-sig"))
            if Path(manifest.get("executable", "")).is_file():
                self.state["build_manifest"] = str(path)
                return path
        raise RuntimeError("No Windows build manifest/executable found. Run windows-build first.")

    def truth_manifest(self):
        candidates = ([Path(self.args.build_manifest).resolve()] if self.args.build_manifest else
                      sorted((ROOT / 'artifacts/phase1').glob('windows-truth-build-*/build-manifest.json'), reverse=True))
        for path in candidates:
            data = json.loads(path.read_text(encoding='utf-8-sig'))
            if data.get('experimental_truth_exporter') and Path(data.get('executable', '')).is_file():
                return path
        raise RuntimeError('No experimental truth player found. Run --only truth-build first.')

    def stage(self, name):
        actions = {
            "prerequisites": self.prerequisites,
            "python": self.python_setup,
            "checks": lambda: self.run([self.python, ROOT / "scripts/check.py"]),
            "unity": self.unity,
            "source": lambda: self.powershell("prepare-windows-awsim.ps1"),
            "map": lambda: self.powershell("fetch-windows-awsim-assets.ps1"),
            "wsl-tools": self.wsl_tools,
            "linux-build": lambda: self.wsl_script("build-local.sh"),
            "windows-build": lambda: self.powershell("build-windows-awsim.ps1", "-EditorPath", self.args.editor),
            "startup": lambda: self.powershell("check-windows-awsim.ps1", "-BuildManifest", self.build_manifest()),
            "dds": lambda: self.run([self.python, ROOT / "scripts/check_windows_wsl_dds.py",
                                     "--build-manifest", self.build_manifest(), "--distro", self.args.distro]),
            "dds-sustained": lambda: self.run([self.python, ROOT / "scripts/check_windows_wsl_dds.py",
                                               "--build-manifest", self.build_manifest(), "--distro", self.args.distro,
                                               "--sustained", "--seconds", "120"]),
            "truth-candidates": lambda: self.run([self.python, ROOT / "scripts/check_windows_wsl_dds.py",
                "--build-manifest", self.build_manifest(), "--distro", self.args.distro,
                "--truth-candidates", "--visible", "--seconds", "60"]),
            "truth-build": lambda: self.powershell('build-windows-truth.ps1', '-EditorPath', self.args.editor),
            "truth-capture": lambda: self.run([self.python, ROOT / 'scripts/check_windows_wsl_dds.py',
                '--build-manifest', self.truth_manifest(), '--distro', self.args.distro,
                '--truth-exporter', '--visible', '--seconds', '60']),
            "truth-qualification": lambda: self.run([self.python, ROOT / 'scripts/check_windows_wsl_dds.py',
                '--build-manifest', self.truth_manifest(), '--distro', self.args.distro,
                '--truth-exporter', '--truth-qualification', '--visible', '--seconds', '100']),
            "autoware-bridge": lambda: self.run([self.python, ROOT / "scripts/check_autoware_bridge.py",
                                                "--build-manifest", self.build_manifest(), "--distro", self.args.distro]),
            "autoware-transport-sustained": lambda: self.run([
                self.python, ROOT / "scripts/check_autoware_bridge.py", "--build-manifest", self.build_manifest(),
                "--distro", self.args.distro, "--sustained", "--seconds", str(self.args.transport_seconds)]),
            "autoware-startup": lambda: self.run([self.python, ROOT / "scripts/check_autoware_bridge.py",
                                                 "--build-manifest", self.build_manifest(), "--distro", self.args.distro,
                                                 "--autoware", "--seconds", str(self.args.startup_seconds)]),
            "autoware-camera-isolation": lambda: self.run([
                self.python, ROOT / "scripts/check_autoware_bridge.py", "--build-manifest", self.build_manifest(),
                "--distro", self.args.distro, "--autoware", "--isolate-camera",
                "--seconds", str(self.args.startup_seconds)]),
            "autoware-camera-raw": lambda: self.run([
                self.python, ROOT / 'scripts/check_autoware_bridge.py', '--build-manifest', self.build_manifest(),
                '--distro', self.args.distro, '--autoware', '--isolate-camera', '--raw-camera',
                '--seconds', str(self.args.startup_seconds)] + (
                    ['--pointcloud-overlay', self.args.pointcloud_overlay] if self.args.pointcloud_overlay else []) + (
                    ['--tensorrt-overlay', self.args.tensorrt_overlay] if self.args.tensorrt_overlay else []) + (
                    ['--vector-map-heightfit'] if self.args.vector_map_heightfit else []) + (
                    ['--route-candidate', self.args.route_candidate] if self.args.route_candidate else [])),
            "autoware-timing": lambda: self.run([
                self.python, ROOT / 'scripts/check_autoware_bridge.py', '--build-manifest', self.build_manifest(),
                '--distro', self.args.distro, '--autoware', '--exclude-camera-image',
                '--disable-command-forwarding', '--seconds', str(self.args.startup_seconds)] + (
                    ['--pointcloud-overlay', self.args.pointcloud_overlay] if self.args.pointcloud_overlay else []) + (
                    ['--tensorrt-overlay', self.args.tensorrt_overlay] if self.args.tensorrt_overlay else []) + (
                    ['--vector-map-heightfit'] if self.args.vector_map_heightfit else [])),
            "command-consumption": lambda: self.run([
                self.python, ROOT / 'scripts/check_autoware_bridge.py', '--build-manifest', self.build_manifest(),
                '--distro', self.args.distro, '--command-consumption', '--seconds', '45']),
            "engagement-readiness": lambda: self.run([
                self.python, ROOT / 'scripts/check_autoware_bridge.py', '--build-manifest', self.truth_manifest(),
                '--distro', self.args.distro, '--autoware', '--exclude-camera-image', '--engagement-readiness',
                '--route-candidate', self.args.route_candidate, '--seconds', str(self.args.startup_seconds)] + (
                    ['--empty-road-perception'] if self.args.empty_road_perception else []) + (
                    ['--pointcloud-overlay', self.args.pointcloud_overlay] if self.args.pointcloud_overlay else []) + (
                    ['--tensorrt-overlay', self.args.tensorrt_overlay] if self.args.tensorrt_overlay else []) + (
                    ['--vector-map-heightfit'] if self.args.vector_map_heightfit else [])),
            "controlled-engagement": lambda: self.run([
                self.python, ROOT / 'scripts/check_autoware_bridge.py', '--build-manifest', self.truth_manifest(),
                '--distro', self.args.distro, '--autoware', '--exclude-camera-image', '--controlled-engagement',
                '--route-candidate', self.args.route_candidate, '--seconds', str(self.args.startup_seconds)] + (
                    ['--empty-road-perception'] if self.args.empty_road_perception else []) + (
                    ['--pointcloud-overlay', self.args.pointcloud_overlay] if self.args.pointcloud_overlay else []) + (
                    ['--tensorrt-overlay', self.args.tensorrt_overlay] if self.args.tensorrt_overlay else []) + (
                    ['--vector-map-heightfit'] if self.args.vector_map_heightfit else [])),
            "emergency-stop-validation": lambda: self.run([
                self.python, ROOT / 'scripts/check_autoware_bridge.py', '--build-manifest', self.truth_manifest(),
                '--distro', self.args.distro, '--autoware', '--exclude-camera-image', '--controlled-engagement',
                '--emergency-stop-validation', '--route-candidate', self.args.route_candidate,
                '--seconds', str(self.args.startup_seconds)] + (
                    ['--empty-road-perception'] if self.args.empty_road_perception else []) + (
                    ['--pointcloud-overlay', self.args.pointcloud_overlay] if self.args.pointcloud_overlay else []) + (
                    ['--tensorrt-overlay', self.args.tensorrt_overlay] if self.args.tensorrt_overlay else []) + (
                    ['--vector-map-heightfit'] if self.args.vector_map_heightfit else [])),
            "route-completion": lambda: self.run([
                self.python, ROOT / 'scripts/check_autoware_bridge.py', '--build-manifest', self.truth_manifest(),
                '--distro', self.args.distro, '--autoware', '--exclude-camera-image', '--route-completion',
                '--route-candidate', self.args.route_candidate, '--seconds', str(self.args.startup_seconds)] + (
                    ['--empty-road-perception'] if self.args.empty_road_perception else []) + (
                    ['--pointcloud-overlay', self.args.pointcloud_overlay] if self.args.pointcloud_overlay else []) + (
                    ['--tensorrt-overlay', self.args.tensorrt_overlay] if self.args.tensorrt_overlay else []) + (
                    ['--vector-map-heightfit'] if self.args.vector_map_heightfit else [])),
            "relay-passthrough": lambda: self.run([
                self.python, ROOT / 'scripts/check_autoware_bridge.py', '--build-manifest', self.truth_manifest(),
                '--distro', self.args.distro, '--autoware', '--exclude-camera-image', '--relay',
                '--seconds', str(self.args.startup_seconds)] + (
                    ['--empty-road-perception'] if self.args.empty_road_perception else []) + (
                    ['--pointcloud-overlay', self.args.pointcloud_overlay] if self.args.pointcloud_overlay else []) + (
                    ['--tensorrt-overlay', self.args.tensorrt_overlay] if self.args.tensorrt_overlay else [])),
            "autoware-diagnostics": lambda: self.run([self.python, ROOT / "scripts/collect_autoware_diagnostics.py",
                                                     "--distro", self.args.distro]),
            "platform-diagnostics": lambda: self.run([
                self.python, ROOT / 'scripts/collect_platform_diagnostics.py', '--distro', self.args.distro,
                '--run-directory', self.args.diagnostic_run]),
            "camera-worker-lifecycle": lambda: self.run([
                self.python, ROOT / 'scripts/check_camera_worker_lifecycle.py', '--distro', self.args.distro]),
        }
        actions[name]()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", action="store_true", help="Print stages without changing anything")
    parser.add_argument("--watch", action="store_true", help="Watch setup progress from another terminal; start no work")
    parser.add_argument("--only", choices=STAGES, help="Run just one stage (requires its existing prerequisites)")
    parser.add_argument("--from-stage", choices=STAGES, help="Resume at this stage; earlier stages are not rerun")
    parser.add_argument("--distro", default="Ubuntu-22.04")
    parser.add_argument("--editor", default=DEFAULT_EDITOR)
    parser.add_argument("--build-manifest", help="Use this existing build for the startup check")
    parser.add_argument('--diagnostic-run', help='Existing artifacts/phase1 run directory for platform-diagnostics')
    parser.add_argument('--pointcloud-overlay', help='Explicit experimental component-install prefix inside the container')
    parser.add_argument('--tensorrt-overlay', help='Explicit isolated TensorRT cache-first install prefix')
    parser.add_argument('--vector-map-heightfit', action='store_true', help='Opt-in initializer memory diagnostic')
    parser.add_argument('--route-candidate', type=Path, help='Opt-in route acceptance; does not engage')
    parser.add_argument('--empty-road-perception', action='store_true',
                        help='Low-memory empty-road profile for readiness or controlled engagement')
    parser.add_argument("--startup-seconds", type=int, default=180,
                        help="Autoware startup observation seconds (30..300; default 180)")
    parser.add_argument("--transport-seconds", type=int, default=180,
                        help="Transport-only sustained observation seconds (30..300; default 180)")
    args = parser.parse_args()
    profile_stages = ('autoware-camera-raw', 'autoware-timing', 'engagement-readiness', 'controlled-engagement',
                      'emergency-stop-validation', 'route-completion')
    if args.vector_map_heightfit and args.only not in profile_stages:
        parser.error('--vector-map-heightfit requires a supported loaded Autoware stage')
    if args.route_candidate and args.only not in (
            'autoware-camera-raw', 'engagement-readiness', 'controlled-engagement',
            'emergency-stop-validation', 'route-completion'):
        parser.error('--route-candidate requires a supported bounded route stage')
    if args.empty_road_perception and args.only not in (
            'engagement-readiness', 'controlled-engagement', 'emergency-stop-validation', 'route-completion',
            'relay-passthrough'):
        parser.error('--empty-road-perception requires engagement-readiness, controlled-engagement or relay-passthrough')
    if args.pointcloud_overlay and args.only not in profile_stages:
        parser.error('--pointcloud-overlay requires a supported loaded Autoware stage')
    if args.tensorrt_overlay and args.only not in profile_stages:
        parser.error('--tensorrt-overlay requires a supported loaded Autoware stage')
    if not 30 <= args.startup_seconds <= 300:
        parser.error("--startup-seconds must be 30..300")
    if not 30 <= args.transport_seconds <= 300:
        parser.error("--transport-seconds must be 30..300")
    if args.watch:
        if args.plan or args.only or args.from_stage:
            parser.error("Use --watch by itself")
        return watch()
    if args.only and args.from_stage:
        parser.error("Use --only or --from-stage, not both")
    if 'platform-diagnostics' in (args.only, args.from_stage) and not args.diagnostic_run:
        parser.error('platform-diagnostics requires --diagnostic-run artifacts/phase1/autoware-bridge-<timestamp>')
    stages = list(STAGES)
    if args.only:
        stages = [args.only]
    elif args.from_stage:
        stages = stages[stages.index(args.from_stage):]
    for opt_in in ('autoware-camera-isolation', 'autoware-camera-raw', 'platform-diagnostics', 'camera-worker-lifecycle',
                   'truth-candidates', 'truth-build', 'truth-capture', 'truth-qualification', 'relay-passthrough'):
        if opt_in not in (args.only, args.from_stage):
            stages = [stage for stage in stages if stage != opt_in]
    print("DriveGuard setup: Windows AWSIM + Autoware in Ubuntu 22.04 WSL", flush=True)
    for index, stage in enumerate(stages, 1):
        print(f"{index:02d}. {stage}: {STAGES[stage]}", flush=True)
    print("Manual prerequisites: Windows GPU driver, Ubuntu 22.04 WSL, Unity account/license/Editor.")
    print("Runtime gates: DDS/sensor evidence, sustained operation and the manual Autoware baseline.")
    if args.plan:
        return 0
    if os.name != "nt":
        parser.error("Execution requires Windows; --plan is available on other platforms")
    directory = ROOT / "artifacts/setup" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory.mkdir(parents=True)
    setup = Setup(args, directory)
    setup.state["selected_stages"] = stages
    latest = directory.parent / "latest.json.tmp"
    latest.write_text(json.dumps({"run_directory": str(directory)}), encoding="utf-8")
    latest.replace(directory.parent / "latest.json")
    print(f"Progress and command logs: {directory}", flush=True)
    current = None
    run_started = time.monotonic()
    try:
        for index, current in enumerate(stages, 1):
            print(f"\n[{index}/{len(stages)}] START {current}: {STAGES[current]}", flush=True)
            setup.state["stages"][current] = {"status": "running", "started_utc": utc()}
            setup.save()
            progress = Progress(directory, len(stages))
            progress.completed = index - 1
            progress.stage = current
            # Keep elapsed time for this run, not just the current stage.
            progress.started = run_started
            setup.progress = progress
            progress.start()
            stage_status = "failed"
            try:
                setup.stage(current)
                stage_status = "completed"
                with progress.lock:
                    progress.completed = index
            except KeyboardInterrupt:
                stage_status = "interrupted"
                raise
            finally:
                progress.finish(stage_status)
                setup.progress = None
            setup.state["stages"][current].update(status="completed", finished_utc=utc())
            setup.save()
            planner_code, _ = setup.run([setup.python, ROOT / "scripts/update_project_planner.py"], check=False)
            if planner_code:
                setup.inform("WARNING: project planner refresh failed; the completed stage remains valid.")
            print(f"[{index}/{len(stages)}] DONE {current}", flush=True)
        setup.state["status"] = "completed_selected_stages"
        print("\nRequested setup stages completed. See their evidence; sustained operation and driving remain unvalidated.")
        return 0
    except (RuntimeError, OSError, ValueError, KeyboardInterrupt) as error:
        setup.state["status"] = "interrupted" if isinstance(error, KeyboardInterrupt) else "failed"
        if current:
            setup.state["stages"][current].update(status=setup.state["status"], error=str(error))
            print(f"\nSTOPPED at {current}: {error}\nResume: python setup.py --from-stage {current}", flush=True)
        return 1
    finally:
        setup.state["finished_utc"] = utc()
        setup.save()


if __name__ == "__main__":
    raise SystemExit(main())
