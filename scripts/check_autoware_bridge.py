"""Bounded Windows -> TCP bridge -> two independent UDP receiver processes.

Default mode does not launch Autoware or send vehicle commands. --autoware observes
a bounded stack startup with command forwarding, but never requests a route/engagement.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time
import uuid

from check_relay_no_bypass import evaluate as evaluate_no_bypass, load_topics as load_endpoint_topics
from check_windows_wsl_dds import ROOT, configuration, run
from timestamp_trace import analyze_session


def baseline_core_inputs(root):
    core = root / 'src/driveguard_core/driveguard_core'
    return {'driveguard_core/' + path.name: path
            for path in core.iterdir() if path.suffix in ('.py', '.json')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-manifest", required=True, type=Path)
    parser.add_argument("--distro", default="Ubuntu-22.04")
    parser.add_argument("--seconds", type=int, default=90)
    parser.add_argument("--autoware", action="store_true")
    parser.add_argument('--command-consumption', action='store_true',
                        help='Hazard-light command/status proof only; never command motion or engagement')
    parser.add_argument('--isolate-camera', action='store_true', help='Loaded camera-publication diagnostic only')
    parser.add_argument('--raw-camera', action='store_true', help='Use raw serialized Image callbacks in camera isolation')
    parser.add_argument('--exclude-camera-image', action='store_true',
                        help='Timing A/B: omit Image forwarding while retaining camera metadata')
    parser.add_argument('--disable-command-forwarding', action='store_true',
                        help='Do not expose Autoware control-command routes to the simulator')
    parser.add_argument('--vector-map-heightfit', action='store_true', help='Opt-in initializer memory diagnostic')
    parser.add_argument('--route-candidate', type=Path, help='Explicit opt-in route acceptance only; no engagement')
    parser.add_argument('--engagement-readiness', action='store_true',
                        help='After route acceptance, passively verify mode/trajectory/readers; never engage')
    parser.add_argument('--controlled-engagement', action='store_true',
                        help='Abort-first simulator autonomous-mode probe with mandatory STOP fallback')
    parser.add_argument('--emergency-stop-validation', action='store_true',
                        help='Controlled engagement that immediately exercises the emergency STOP fallback')
    parser.add_argument('--route-completion', action='store_true',
                        help='Guarded completion of the frozen route with independent-truth goal and STOP fallback')
    parser.add_argument('--baseline-evidence', action='store_true',
                        help='Opt-in passive active-window truth capture; requires --route-completion')
    parser.add_argument('--empty-road-perception', action='store_true',
                        help='Low-memory empty-object profile; engagement-readiness/controlled-engagement only')
    parser.add_argument('--relay', action='store_true',
                        help='P1-07 pass-through proof: sensor routes publish to relay inputs and sensor_relay.py '
                             'republishes them; endpoint graph must pass the relayed no-bypass check')
    parser.add_argument('--pointcloud-overlay', help='Explicit component-install prefix from the isolated fix build')
    parser.add_argument('--tensorrt-overlay', help='Explicit isolated cache-first TensorRT install prefix')
    parser.add_argument("--sustained", action="store_true",
                        help="Full-window transport-only observation; no Autoware or vehicle commands")
    args = parser.parse_args()
    if args.baseline_evidence and not args.route_completion:
        parser.error('--baseline-evidence requires --route-completion')
    if args.vector_map_heightfit and not args.autoware:
        parser.error('--vector-map-heightfit requires --autoware')
    if args.route_candidate and (not args.autoware or not args.route_candidate.is_file()):
        parser.error('--route-candidate requires --autoware and an existing candidate file')
    if args.engagement_readiness and not args.route_candidate:
        parser.error('--engagement-readiness requires --route-candidate')
    if (args.controlled_engagement or args.route_completion) and not args.route_candidate:
        parser.error('--controlled-engagement/--route-completion requires --route-candidate')
    if args.emergency_stop_validation and not args.controlled_engagement:
        parser.error('--emergency-stop-validation requires --controlled-engagement')
    if sum((args.controlled_engagement, args.engagement_readiness, args.route_completion)) > 1:
        parser.error('readiness, controlled engagement and route completion are separate stages')
    if args.empty_road_perception and not (
            args.engagement_readiness or args.controlled_engagement or args.route_completion or args.relay):
        parser.error('--empty-road-perception requires an engagement readiness, controlled or relay stage')
    if args.relay and not args.autoware:
        parser.error('--relay requires --autoware')
    if args.relay and (args.isolate_camera or args.route_candidate):
        parser.error('--relay is a pass-through startup proof; camera isolation and route stages are separate')
    if args.autoware and args.sustained:
        parser.error('--sustained is transport-only and cannot be combined with --autoware')
    if args.command_consumption and (args.autoware or args.sustained):
        parser.error('--command-consumption is an isolated non-Autoware diagnostic')
    if args.isolate_camera and not args.autoware:
        parser.error('--isolate-camera requires --autoware')
    if args.raw_camera and not args.isolate_camera:
        parser.error('--raw-camera requires --isolate-camera')
    if args.exclude_camera_image and (not args.autoware or args.isolate_camera):
        parser.error('--exclude-camera-image requires non-isolated --autoware')
    if args.disable_command_forwarding and not args.autoware:
        parser.error('--disable-command-forwarding requires --autoware')
    if args.pointcloud_overlay and (not args.autoware or not args.pointcloud_overlay.startswith(
            '/tmp/driveguard-pointcloud-build-') or not args.pointcloud_overlay.endswith('/component-install')):
        parser.error('--pointcloud-overlay requires Autoware and an isolated component-install prefix')
    if not 30 <= args.seconds <= 300:
        parser.error("--seconds must be 30..300")
    if args.tensorrt_overlay and (not args.autoware or not args.tensorrt_overlay.startswith(
            '/tmp/driveguard-tensorrt-build-') or not args.tensorrt_overlay.endswith('/install')):
        parser.error('--tensorrt-overlay requires Autoware and an isolated install prefix')
    manifest = json.loads(args.build_manifest.read_text(encoding="utf-8-sig"))
    if ((args.engagement_readiness or args.controlled_engagement or args.route_completion)
            and manifest.get('experimental_truth_exporter') is not True):
        raise RuntimeError('P1-06 readiness/engagement requires a qualified truth-exporter build manifest')
    executable = Path(manifest["executable"])
    if hashlib.sha256(executable.read_bytes()).hexdigest().upper() != manifest["executable_sha256"].upper():
        raise RuntimeError("Player checksum mismatch")
    for assembly in manifest.get('managed_assemblies', []):
        path = (executable.parent / assembly['path']).resolve()
        if (not path.is_relative_to(executable.parent.resolve()) or
                hashlib.sha256(path.read_bytes()).hexdigest().upper() != assembly['sha256'].upper()):
            raise RuntimeError('Managed assembly identity mismatch')
    if run(["powershell.exe", "-NoProfile", "-Command",
            "@(Get-Process -Name AWSIM -ErrorAction SilentlyContinue).Count"], capture=True) != "0":
        raise RuntimeError("Close the existing AWSIM player before the bridge check")
    wsl = ["wsl.exe", "-d", args.distro, "-u", "root", "--exec"]
    docker = wsl + ["docker"]
    wsl_root = run(wsl + ["wslpath", "-a", ROOT.as_posix()], capture=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory = ROOT / "artifacts/phase1" / ("autoware-bridge-" + stamp)
    directory.mkdir(parents=True)
    remote = "/tmp/driveguard-bridge-" + stamp
    token = str(uuid.uuid4())
    processes, files = {}, []
    player = None
    reader = None
    report = {"status": "starting", "firewall_changed": False,
              "vehicle_commands_enabled": args.autoware or args.command_consumption,
              "mode": "relay-passthrough" if args.relay
              else "autoware-startup" if args.autoware else "command-consumption" if args.command_consumption
              else "bridge-sustained" if args.sustained else "bridge-check",
              "observation_seconds": args.seconds,
              "transport_resources": [], "active_window_tcp_write_errors": [],
              "route_requested": False, "engage_requested": False,
              "tcp_domain": 42, "autoware_domain": 43, "remote_directory": remote,
              "build_manifest": str(args.build_manifest.resolve()), "source_commit": manifest["source_commit"],
              "executable_sha256": manifest["executable_sha256"],
              "scope": "Bounded startup/transport observation only; no driving or command acknowledgement qualification"}
    if args.command_consumption:
        report['scope'] = ('Hazard-light command/status acknowledgement only; no control, gear, emergency, route, '
                           'engagement or driving command')
    report['vector_map_heightfit_requested'] = args.vector_map_heightfit
    report['empty_road_perception'] = args.empty_road_perception
    report['relay_enabled'] = args.relay
    if args.relay:
        report['scope'] = ('P1-07 pass-through relay proof: byte-identical sensor republication and endpoint '
                           'no-bypass verification; no fault behavior, route or engagement')
    if args.route_candidate:
        report['scope'] = 'Bounded route acceptance with explicit candidate; no engagement or driving qualification'
    if args.controlled_engagement or args.route_completion:
        report['scope'] = 'Simulator-only abort-first autonomous transition with mandatory STOP verification'
    if args.isolate_camera:
        report['mode'] = 'autoware-camera-raw' if args.raw_camera else 'autoware-camera-isolation'
        report['camera_input_mode'] = 'raw_serialized_bytes' if args.raw_camera else 'typed_message'
        report['experimental_image_policy'] = 'Separate process; one pending image; drop newest when full; not a baseline'
    if args.sustained:
        report['comparison_scope'] = ('Autoware not launched; its subscribers and reverse vehicle-command traffic are absent. '
                                      'Route configuration/QoS unchanged; this is not a compute-only intervention.')
        report['liveness_criteria'] = {'max_silence_seconds': 5, 'minimum_receive_span_seconds': args.seconds / 2,
                                       'clock_backward_steps_allowed': 0, 'imu_freshness_qualified': False}

    def host_path(path):
        return wsl_root + "/" + path.resolve().relative_to(ROOT).as_posix()

    def copy_out(name, required=True):
        return run(docker + ["cp", "driveguard-dev:" + remote + "/" + name, host_path(directory / name)], check=required)

    def start_ros(name, domain, uri, command):
        log = (directory / (name + ".log")).open("w", encoding="utf-8")
        files.append(log)
        shell = "set -e; source /opt/ros/humble/setup.bash; source /home/dev/autoware/install/setup.bash; exec " + command
        cmd = docker + ["exec", "-e", "ROS_DOMAIN_ID=" + str(domain), "-e", "ROS_LOCALHOST_ONLY=0",
                        "-e", "RMW_IMPLEMENTATION=rmw_cyclonedds_cpp", "-e", "CYCLONEDDS_URI=" + uri,
                        *(["-e", "DRIVEGUARD_POINTCLOUD_OVERLAY=" + args.pointcloud_overlay]
                          if name == 'autoware' and args.pointcloud_overlay else []),
                        *(["-e", "DRIVEGUARD_TENSORRT_OVERLAY=" + args.tensorrt_overlay]
                          if name == 'autoware' and args.tensorrt_overlay else []),
                        *(["-e", "DRIVEGUARD_ALLOW_RECEIVE_ONLY=1"]
                          if name == 'autoware' and args.disable_command_forwarding else []),
                        *(["-e", "DRIVEGUARD_EMPTY_ROAD_PERCEPTION=1"]
                          if name == 'autoware' and args.empty_road_perception else []),
                        *(["-e", "DRIVEGUARD_DISABLE_TRAFFIC_LIGHT_RECOGNITION=1"]
                          if name == 'autoware' and args.exclude_camera_image else []),
                        "driveguard-dev", "bash", "-c", shell]
        print("COMMAND: " + subprocess.list2cmdline(cmd), flush=True)
        processes[name] = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)

    def signal_ros(script, sig="INT"):
        run(docker + ["exec", "driveguard-dev", "pkill", "-" + sig,
                      "-f", "^python3 -u " + remote + "/" + script], check=False)

    try:
        configuration(directory / "windows.xml", "127.0.0.1", "127.0.0.1:19542", transport="tcp")
        configuration(directory / "tcp.xml", "127.0.0.1", None, transport="tcp", port=19542)
        run(docker + ["start", "driveguard-dev"])
        report["container_image_id"] = run(docker + ["inspect", "--format", "{{.Image}}", "driveguard-dev"], capture=True)
        report["container_network_mode"] = run(
            docker + ["inspect", "--format", "{{.HostConfig.NetworkMode}}", "driveguard-dev"], capture=True)
        if report["container_network_mode"] != "host":
            raise RuntimeError("This localhost forwarding setup requires the existing host-network container")
        if args.tensorrt_overlay:
            verify_trt = ('import hashlib,sys; from pathlib import Path; p=Path(sys.argv[1]); '
                          'h=hashlib.sha256((p/"autoware_tensorrt_common/lib/libautoware_tensorrt_common.so").read_bytes()).hexdigest(); '
                          'print(h); sys.exit(0 if h=="bace3eacdc9b885a2aada9d33c23e8f5c1c5e58d443bd9d5f5f2226ac31d9de2" else 1)')
            report['tensorrt_overlay'] = {'prefix': args.tensorrt_overlay, 'library_sha256': run(
                docker + ['exec', 'driveguard-dev', 'python3', '-c', verify_trt, args.tensorrt_overlay], capture=True)}
        if args.pointcloud_overlay:
            verify = (
                'import hashlib,json,sys; from pathlib import Path; p=Path(sys.argv[1]); '
                'm=json.loads((p.parent/"component-build.json").read_text()); '
                'library=p/"autoware_pointcloud_preprocessor/lib"/("lib"+m["target"]+".so"); '
                'digest=hashlib.sha256(library.read_bytes()).hexdigest(); '
                'valid=m["status"]=="component_built" and m["setup"]==str(p/"setup.bash") '
                'and (p/"setup.bash").is_file() and digest==m["library_sha256"]; '
                'm["verified_library_sha256"]=digest; print(json.dumps(m)); '
                'sys.exit(0 if valid else 1)'
            )
            report['pointcloud_overlay'] = json.loads(run(
                docker + ['exec', 'driveguard-dev', 'python3', '-c', verify, args.pointcloud_overlay], capture=True))
        if (args.autoware or args.sustained) and run(docker + ["exec", "driveguard-dev", "pgrep", "-f",
                                            "[r]os2 launch autoware_launch e2e_simulator.launch.xml"], check=False) == 0:
            raise RuntimeError("Autoware is already running; refusing a second startup session")
        run(docker + ["exec", "driveguard-dev", "mkdir", "-p", remote])
        inputs = {
            "windows.xml": directory / "windows.xml",
            "tcp.xml": directory / "tcp.xml",
            "udp.xml": ROOT / "config/dds/autoware-local.xml",
            "routes.json": ROOT / ("config/dds/windows-bridge-routes-relay.json" if args.relay
                                   else "config/dds/windows-bridge-routes.json"),
            "bridge.py": ROOT / "scripts/ros_transport_bridge.py",
            "bounded_publish_worker.py": ROOT / "scripts/bounded_publish_worker.py",
            "probe.py": ROOT / "scripts/probe_simulator_topics.py",
            "truth_contract.py": ROOT / "scripts/truth_contract.py",
            "autoware.sh": ROOT / "scripts/launch/autoware_windows_tcp.sh",
            "supervisor.py": ROOT / "scripts/autoware_startup_supervisor.py",
            "prepare_overlay.py": ROOT / "scripts/prepare_simulator_overlay.py",
            "timestamp_trace.py": ROOT / "scripts/timestamp_trace.py",
            "timing_window.py": ROOT / "scripts/timing_window.py",
            "command_probe.py": ROOT / "scripts/probe_command_consumption.py",
            "camera_publish_worker.py": ROOT / "scripts/camera_publish_worker.py",
            "background_sampler.py": ROOT / "scripts/background_sampler.py",
            "liveness_watchdog.py": ROOT / "scripts/liveness_watchdog.py",
            "process_exit_observer.py": ROOT / "scripts/process_exit_observer.py",
            "process_memory.py": ROOT / "scripts/process_memory.py",
            "p104_interface_probe.py": ROOT / "scripts/p104_interface_probe.py",
        }
        if args.relay:
            inputs.update({"relay.py": ROOT / "scripts/sensor_relay.py",
                           "relay-inventory.json": ROOT / "config/dds/relay-inventory.json"})
        if args.route_candidate:
            inputs.update({'route-candidate.json': args.route_candidate,
                           'route_check.py': ROOT/'scripts/check_baseline_route.py',
                           'engagement_readiness.py': ROOT/'scripts/check_engagement_readiness.py',
                           'check_engagement_readiness.py': ROOT/'scripts/check_engagement_readiness.py',
                           'controlled_engagement.py': ROOT/'scripts/controlled_engagement.py',
                           'review_localization_readiness.py': ROOT/'scripts/review_localization_readiness.py',
                           'truth_goal.py': ROOT/'scripts/truth_goal.py'})
        if args.baseline_evidence:
            inputs.update(baseline_core_inputs(ROOT))
            run(docker + ['exec', 'driveguard-dev', 'mkdir', '-p', remote + '/driveguard_core'])
        report["input_sha256"] = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in inputs.items()}
        for name, path in inputs.items():
            run(docker + ["cp", host_path(path), "driveguard-dev:" + remote + "/" + name])
        run(docker + ["exec", "driveguard-dev", "bash", "-n", remote + "/autoware.sh"])
        run(docker + ["exec", "driveguard-dev", "python3", "-m", "py_compile",
                      remote + "/bridge.py", remote + "/bounded_publish_worker.py", remote + "/probe.py",
                      remote + "/supervisor.py", remote + "/prepare_overlay.py",
                      remote + "/timestamp_trace.py", remote + '/camera_publish_worker.py',
                      remote + '/background_sampler.py', remote + '/liveness_watchdog.py',
                      remote + '/process_exit_observer.py', remote + '/process_memory.py',
                      remote + '/timing_window.py', remote + '/command_probe.py'])
        if args.engagement_readiness or args.controlled_engagement or args.route_completion:
            run(docker + ['exec', 'driveguard-dev', 'python3', '-m', 'py_compile',
                          remote + '/engagement_readiness.py', remote + '/controlled_engagement.py'])
        if args.baseline_evidence:
            run(docker + ['exec', 'driveguard-dev', 'python3', '-m', 'py_compile',
                          remote + '/driveguard_core/capture.py', remote + '/driveguard_core/monitor.py'])
        if args.relay:
            run(docker + ['exec', 'driveguard-dev', 'python3', '-m', 'py_compile', remote + '/relay.py'])
        if args.autoware:
            shell = ("set -e; source /opt/ros/humble/setup.bash; source /home/dev/autoware/install/setup.bash; "
                     "exec python3 " + shlex.quote(remote + "/prepare_overlay.py") + " --session " + shlex.quote(remote))
            if args.vector_map_heightfit:
                shell += ' --vector-map-heightfit'
            if args.exclude_camera_image:
                shell += ' --disable-traffic-light-recognition'
            if args.empty_road_perception:
                shell += ' --empty-road-perception'
            run(docker + ["exec", "driveguard-dev", "bash", "-c", shell])
            copy_out("sensor-overlay.json")
        tcp_uri, udp_uri = "file://" + remote + "/tcp.xml", "file://" + remote + "/udp.xml"
        bridge_seconds = args.seconds * 2 + 120 if args.autoware else args.seconds + 60
        command = ("python3 -u " + remote + "/bridge.py --routes " + remote + "/routes.json --output "
                   + remote + "/bridge.json --seconds " + str(bridge_seconds) + " --probe-token " + shlex.quote(token))
        if (args.autoware or args.command_consumption) and not args.disable_command_forwarding:
            command += " --enable-commands"
        if args.exclude_camera_image:
            command += ' --exclude-camera-image'
        if args.isolate_camera:
            command += ' --isolate-camera'
        if args.raw_camera:
            command += ' --raw-camera'
        start_ros("bridge", 42, tcp_uri + "," + udp_uri, command)
        # Check message package resolution and both domains before starting GPU work.
        ready_deadline = time.monotonic() + 40
        ready = False
        while time.monotonic() < ready_deadline and processes["bridge"].poll() is None:
            if copy_out("bridge.json", required=False) == 0:
                state = json.loads((directory / "bridge.json").read_text())
                if state.get("status") == "running":
                    ready = True
                    break
                if state.get("status") == "failed":
                    raise RuntimeError("Bridge initialization failed: " + state.get("error", "see bridge.log"))
            print("BRIDGE CHECK: waiting for message schemas and TCP/UDP contexts", flush=True)
            time.sleep(2)
        if not ready:
            raise RuntimeError("Bridge did not become ready; inspect bridge.log")
        if args.relay:
            # The relay must outlive the bridge so queued sensor payloads drain onto the original names.
            start_ros("relay", 43, udp_uri, "python3 -u " + remote + "/relay.py --inventory " + remote
                      + "/relay-inventory.json --output " + remote + "/relay.json --domain 43 --seconds "
                      + str(bridge_seconds + 30))
            relay_deadline = time.monotonic() + 30
            relay_ready = False
            while time.monotonic() < relay_deadline and processes["relay"].poll() is None:
                if copy_out("relay.json", required=False) == 0:
                    relay_state = json.loads((directory / "relay.json").read_text())
                    if relay_state.get("status") == "running":
                        relay_ready = True
                        break
                    if relay_state.get("status") == "failed":
                        raise RuntimeError("Relay initialization failed: " + relay_state.get("error", "see relay.log"))
                print("RELAY CHECK: waiting for pass-through subscriptions", flush=True)
                time.sleep(2)
            if not relay_ready:
                raise RuntimeError("Sensor relay did not become ready; inspect relay.log")
        for index in (1, 2):
            command = ("python3 -u " + remote + "/probe.py --seconds " + str(args.seconds)
                       + " --node-name driveguard_bridge_probe_" + str(index)
                       + " --output " + remote + "/receiver" + str(index) + ".json")
            if manifest.get('experimental_truth_exporter'):
                command += ' --require-truth'
            if index == 1:
                command += " --canary-token " + shlex.quote(token)
                if args.sustained:
                    command += " --trace-timestamps"
            if args.sustained:
                command += " --sustained"
            start_ros("receiver" + str(index), 43, udp_uri, command)
        environment = os.environ.copy()
        environment.update(ROS_DOMAIN_ID="42", ROS_LOCALHOST_ONLY="0", RMW_IMPLEMENTATION="rmw_cyclonedds_cpp",
                           CYCLONEDDS_URI=(directory / "windows.xml").as_posix())
        native = (directory / "native.log").open("w", encoding="utf-8")
        files.append(native)
        cmd = [str(executable), "-batchmode", "-screen-width", "1280", "-screen-height", "720",
               "-logFile", str(directory / "Player.log")]
        print("COMMAND: " + subprocess.list2cmdline(cmd), flush=True)
        player = subprocess.Popen(cmd, env=environment, stdout=native, stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
        report["player_pid"] = player.pid
        if args.command_consumption:
            start_ros('command_probe', 43, udp_uri, 'python3 -u ' + remote
                      + '/command_probe.py --output ' + remote + '/command-consumption.json --seconds 45')
        deadline = time.monotonic() + args.seconds + 15
        next_resource = 0
        while any(processes["receiver" + str(i)].poll() is None for i in (1, 2)):
            if (time.monotonic() >= deadline or player.poll() is not None or processes["bridge"].poll() is not None
                    or (args.relay and processes["relay"].poll() is not None)):
                raise RuntimeError("Bridge/relay/player exited or receiver deadline exceeded")
            for index in (1, 2):
                process = processes["receiver" + str(index)]
                if process.poll() not in (None, 0):
                    raise RuntimeError("Receiver " + str(index) + " failed; inspect its log")
            if reader is None and (directory / "Player.log").exists():
                reader = (directory / "Player.log").open(encoding="utf-8", errors="replace")
            if reader and any(marker in reader.read(65536) for marker in
                              ("RuntimeError:", "RGLException:", "NullReferenceException:")):
                raise RuntimeError("Player initialization failed; inspect Player.log")
            profile = ("disabled for timing A/B" if args.disable_command_forwarding
                       else "enabled for hazard-only diagnostic" if args.command_consumption
                       else "enabled for startup" if args.autoware else "disabled")
            print("SESSION: two independent UDP receivers observing clock/LiDAR; command forwarding "
                  + profile, flush=True)
            if args.sustained and time.monotonic() >= next_resource:
                resource = {'host_monotonic': time.monotonic(),
                            'utc': datetime.now(timezone.utc).isoformat()}
                for label, command in (
                        ('memory', ['cat', '/proc/meminfo']),
                        ('gpu', ['nvidia-smi', '--query-gpu=memory.used,memory.free,memory.total,utilization.gpu',
                                 '--format=csv,noheader,nounits'])):
                    try:
                        value = subprocess.run(docker + ['exec', 'driveguard-dev'] + command,
                                               capture_output=True, text=True, timeout=5)
                        resource[label] = {'returncode': value.returncode, 'stdout': value.stdout, 'stderr': value.stderr}
                    except (OSError, subprocess.TimeoutExpired) as error:
                        resource[label] = {'error': str(error)}
                report['transport_resources'].append(resource)
                print('TRANSPORT ONLY: full-window observation; Autoware not launched; GPU '
                      + resource['gpu'].get('stdout', 'unavailable').strip(), flush=True)
                progress = (directory / 'receiver1.log').read_text(encoding='utf-8', errors='replace')
                counts = [line for line in progress.splitlines() if line.startswith('RECEIVER:')]
                print('TRANSPORT PROGRESS: ' + (counts[-1] if counts else 'awaiting first samples'), flush=True)
                next_resource = time.monotonic() + 15
            time.sleep(3)
        if args.sustained:
            # Capture errors while bridge/player are still running, excluding intentional shutdown effects.
            active_log = (directory / 'Player.log').read_text(encoding='utf-8', errors='replace')
            report['active_window_tcp_write_errors'] = [line for line in active_log.splitlines()
                                                       if 'tcp abandoning write' in line.lower()]
        for index in (1, 2):
            name = "receiver" + str(index)
            copy_out(name + ".json")
            data = json.loads((directory / (name + ".json")).read_text())
            if args.sustained:
                if data.get('mode') != 'sustained' or data.get('elapsed_seconds', 0) < args.seconds:
                    raise RuntimeError(name + ' did not complete its sustained observation window')
                if any(namespace.rstrip('/') == '/' + group or namespace.startswith('/' + group + '/')
                       for _, namespace in data.get('nodes', [])
                       for group in ('localization', 'perception', 'planning', 'control')):
                    raise RuntimeError('Autoware namespace nodes observed during transport-only test')
            if processes[name].returncode != 0 or data.get("status") != "passed":
                raise RuntimeError(name + " did not receive valid clock/LiDAR")
            expected_lidar_publisher = "driveguard_sensor_relay" if args.relay else "driveguard_bridge_local"
            for topic, publisher_name in (("/clock", "driveguard_bridge_local"),
                                          ("/sensing/lidar/top/pointcloud_raw", expected_lidar_publisher)):
                if not any(p["node_name"] == publisher_name for p in data["publishers"].get(topic, [])):
                    raise RuntimeError("Expected publisher " + publisher_name + " missing for " + topic)
        if args.sustained and report['active_window_tcp_write_errors']:
            raise RuntimeError('Windows DDS abandoned a TCP write during sustained transport observation')
        if args.command_consumption:
            processes['command_probe'].wait(timeout=55)
            copy_out('command-consumption.json')
            consumption = json.loads((directory / 'command-consumption.json').read_text())
            report['command_consumption_status'] = consumption.get('status')
            report['route_requested'] = consumption.get('route_requested', False)
            report['engage_requested'] = consumption.get('engage_requested', False)
            if processes['command_probe'].returncode != 0 or consumption.get('status') != 'passed':
                raise RuntimeError('Hazard-light command consumption failed; inspect command-consumption.json')
        if args.autoware:
            command = ("python3 -u " + remote + "/supervisor.py --session " + remote
                       + " --seconds " + str(args.seconds))
            start_ros('p104', 43, udp_uri, 'python3 -u ' + remote + '/p104_interface_probe.py --output '
                      + remote + '/p104-interfaces.json --seconds ' + str(args.seconds))
            start_ros("autoware", 43, udp_uri, command)
            if args.route_candidate:
                start_ros('route_check', 43, udp_uri, 'python3 -u '+remote+'/route_check.py --candidate '
                          +remote+'/route-candidate.json --output '+remote+'/route-acceptance.json --seconds '+str(args.seconds-10))
                if args.engagement_readiness:
                    start_ros('engagement_readiness', 43, udp_uri, 'python3 -u '+remote
                              +'/engagement_readiness.py --session '+remote+' --output '+remote
                              +'/engagement-readiness.json --seconds '+str(args.seconds-10))
                if args.controlled_engagement:
                    controlled_name = ('emergency-brake-validation.json' if args.emergency_stop_validation
                                       else 'controlled-engagement.json')
                    start_ros('controlled_engagement', 43, udp_uri, 'python3 -u '+remote
                              +'/controlled_engagement.py --session '+remote+' --output '+remote
                              +'/'+controlled_name+' --seconds '+str(args.seconds-10)
                              +(' --emergency-after-seconds 0' if args.emergency_stop_validation else ''))
                if args.route_completion:
                    candidate = json.loads(args.route_candidate.read_text())
                    maximum_distance = float(candidate['candidate']['forward_distance_m']) + 3.0
                    start_ros('route_completion', 43, udp_uri, 'python3 -u '+remote
                              +'/controlled_engagement.py --session '+remote+' --output '+remote
                              +'/route-completion.json --seconds '+str(args.seconds-10)
                              +' --engaged-seconds 60 --maximum-speed 3 --velocity-limit 2 '
                              +'--maximum-distance '
                              +str(maximum_distance)+' --goal-candidate '+remote+'/route-candidate.json'
                              +(' --capture-evidence' if args.baseline_evidence else ''))
                route_output = (directory/'route_check.log').open(encoding='utf-8', errors='replace')
                files.append(route_output)
                readiness_output = ((directory/'engagement_readiness.log').open(encoding='utf-8', errors='replace')
                                    if args.engagement_readiness else None)
                if readiness_output:
                    files.append(readiness_output)
                controlled_output = ((directory/'controlled_engagement.log').open(encoding='utf-8', errors='replace')
                                     if args.controlled_engagement else None)
                if controlled_output:
                    files.append(controlled_output)
                completion_output = ((directory/'route_completion.log').open(encoding='utf-8', errors='replace')
                                     if args.route_completion else None)
                if completion_output:
                    files.append(completion_output)
            with (directory / "autoware.log").open(encoding="utf-8", errors="replace") as output:
                deadline = time.monotonic() + args.seconds + 60
                next_camera_status = 0
                while processes["autoware"].poll() is None:
                    if time.monotonic() > deadline:
                        raise RuntimeError("Autoware supervisor exceeded its observation/shutdown deadline")
                    if (player.poll() is not None or processes["bridge"].poll() is not None
                            or (args.relay and processes["relay"].poll() is not None)):
                        raise RuntimeError("Player, bridge or relay exited during Autoware startup")
                    if reader and any(marker in reader.read(65536) for marker in
                                      ("RuntimeError:", "RGLException:", "NullReferenceException:", "TypeInitializationException:")):
                        raise RuntimeError("Player error during Autoware startup; inspect Player.log")
                    chunk = output.read(16384)
                    if chunk:
                        print(chunk, end="", flush=True)
                    if args.route_candidate:
                        route_chunk = route_output.read(8192)
                        if route_chunk:
                            print(route_chunk, end='', flush=True)
                        if readiness_output:
                            readiness_chunk = readiness_output.read(8192)
                            if readiness_chunk:
                                print(readiness_chunk, end='', flush=True)
                        if controlled_output:
                            controlled_chunk = controlled_output.read(8192)
                            if controlled_chunk:
                                print(controlled_chunk, end='', flush=True)
                    if args.isolate_camera and time.monotonic() >= next_camera_status:
                        if copy_out('bridge.json', required=False) == 0:
                            bridge_state = json.loads((directory / 'bridge.json').read_text())
                            camera_status = dict(bridge_state.get('camera_isolation', {}))
                            for field in ('camera_input_mode', 'camera_received_count', 'camera_received_payload_bytes',
                                          'max_camera_enqueue_callback_seconds', 'max_camera_serialization_seconds',
                                          'max_main_loop_gap_seconds'):
                                camera_status[field] = bridge_state.get(field)
                            print('CAMERA DIAGNOSTIC: ' + json.dumps(camera_status), flush=True)
                        next_camera_status = time.monotonic() + 15
                    print('AUTOWARE ROUTE CHECK: engagement disabled; see route_check.log' if args.route_candidate else
                          "AUTOWARE STARTUP: observing stack/resources; no route or engage requested", flush=True)
                    time.sleep(3)
            copy_out("startup.json")
            copy_out("autoware-stack.log")
            startup = json.loads((directory / "startup.json").read_text())
            if processes["autoware"].returncode != 0 or startup.get("status") != "startup_observed":
                raise RuntimeError("Autoware startup qualification: " + startup.get("status", "unknown")
                                   + "; inspect startup.json and autoware-stack.log")
            report["startup_status"] = startup["status"]
            processes['p104'].wait(timeout=15)
            if processes['p104'].returncode != 0:
                raise RuntimeError('Dedicated P1-04 interface receiver failed; inspect p104.log')
            copy_out('p104-interfaces.json')
            if args.route_candidate:
                processes['route_check'].wait(timeout=10)
                copy_out('route-acceptance.json')
                route = json.loads((directory/'route-acceptance.json').read_text())
                report['route_requested'] = route.get('route_requested', False)
                report['route_acceptance_status'] = route['status']
                if processes['route_check'].returncode != 0 or route['status'] != 'route_accepted':
                    raise RuntimeError('Route acceptance failed; inspect route-acceptance.json')
                if args.engagement_readiness:
                    processes['engagement_readiness'].wait(timeout=10)
                    copy_out('engagement-readiness.json')
                    readiness = json.loads((directory/'engagement-readiness.json').read_text())
                    report['engagement_readiness_status'] = readiness.get('status')
                    if processes['engagement_readiness'].returncode != 0 or readiness.get('status') != 'ready':
                        raise RuntimeError('Engagement readiness failed; inspect engagement-readiness.json')
                if args.controlled_engagement:
                    processes['controlled_engagement'].wait(timeout=15)
                    controlled_name = ('emergency-brake-validation.json' if args.emergency_stop_validation
                                       else 'controlled-engagement.json')
                    copy_out(controlled_name)
                    controlled = json.loads((directory/controlled_name).read_text())
                    report['engage_requested'] = controlled.get('engage_requested', False)
                    report['stop_requested'] = controlled.get('stop_requested', False)
                    report['stop_confirmed'] = controlled.get('stop_confirmed', False)
                    report['controlled_engagement_status'] = controlled.get('status')
                    report['emergency_brake_requested'] = controlled.get('emergency_brake_requested', False)
                    report['emergency_brake_cleared'] = controlled.get('emergency_brake_cleared', False)
                    if args.emergency_stop_validation and not (
                            controlled.get('emergency_brake_requested') is True
                            and controlled.get('emergency_brake_cleared') is True):
                        raise RuntimeError('Emergency brake path was not exercised and safely cleared')
                    if processes['controlled_engagement'].returncode != 0 or controlled.get('status') != 'passed':
                        raise RuntimeError('Controlled engagement failed; inspect ' + controlled_name)
                if args.route_completion:
                    processes['route_completion'].wait(timeout=15)
                    copy_out('route-completion.json')
                    if args.baseline_evidence:
                        copy_out('baseline-evidence.json')
                    completion = json.loads((directory/'route-completion.json').read_text())
                    if args.baseline_evidence:
                        report['baseline_capture_issues'] = completion.get('baseline_capture_issues')
                        report['clock_origin_s'] = completion.get('clock_origin_s')
                        evidence = json.loads((directory/'baseline-evidence.json').read_text())
                        if (completion.get('baseline_capture_issues') != []
                                or completion.get('clock_origin_s') is None
                                or len(evidence.get('observations', [])) < 2):
                            raise RuntimeError('Requested baseline capture is incomplete; inspect retained evidence')
                    report['engage_requested'] = completion.get('engage_requested', False)
                    report['stop_requested'] = completion.get('stop_requested', False)
                    report['stop_confirmed'] = completion.get('stop_confirmed', False)
                    report['route_completion_status'] = completion.get('status')
                    report['goal_completed'] = completion.get('goal_completed', False)
                    if processes['route_completion'].returncode != 0 or completion.get('status') != 'passed':
                        raise RuntimeError('Route completion failed; inspect route-completion.json')
        # Graceful stop flushes final canary/counter evidence.
        signal_ros("bridge.py")
        processes["bridge"].wait(timeout=20 if args.isolate_camera else 10)
        copy_out("bridge.json")
        state = json.loads((directory / "bridge.json").read_text())
        if processes["bridge"].returncode != 0 or state.get("status") != "stopped":
            raise RuntimeError("Bridge did not stop cleanly")
        if state.get("effective_domains") != [42, 43]:
            raise RuntimeError("Effective bridge domains differ from the intended isolated domains")
        if not state.get("canary_received_in_tcp_domain"):
            raise RuntimeError("Reverse UDP-to-TCP canary not observed")
        if args.relay:
            # Bridge stopped first, so the relay can drain its queued sensor payloads before stopping.
            signal_ros("relay.py")
            processes["relay"].wait(timeout=15)
            copy_out("relay.json")
            relay_state = json.loads((directory / "relay.json").read_text())
            if processes["relay"].returncode != 0 or relay_state.get("status") != "stopped":
                raise RuntimeError("Sensor relay did not stop cleanly; inspect relay.json and relay.log")
            inventory = json.loads((ROOT / "config/dds/relay-inventory.json").read_text(encoding="utf-8"))
            relay_counts = {topic: value.get("count", 0) for topic, value in relay_state.get("forwarded", {}).items()}
            silent = [target["topic"] for target in inventory["targets"] if relay_counts.get(target["topic"], 0) < 1]
            if silent:
                raise RuntimeError("No traffic crossed the relay for: " + ", ".join(silent))
            report["relay_forwarded"] = relay_state.get("forwarded", {})
            report["relay_matched_output_readers"] = relay_state.get("matched_output_readers", {})
            report["relay_max_latency_seconds"] = {
                topic: value.get("max_relay_seconds") for topic, value in relay_state.get("forwarded", {}).items()}
            verdict = evaluate_no_bypass(load_endpoint_topics(directory / "startup.json"), inventory, "relayed")
            verdict["interfaces"] = "startup.json runtime_interfaces, this run"
            (directory / "p107-no-bypass.json").write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
            report["no_bypass_status"] = verdict["status"]
            if verdict["status"] != "passed":
                raise RuntimeError("No-bypass endpoint verification failed; inspect p107-no-bypass.json")
        if args.command_consumption:
            topic = '/control/command/hazard_lights_cmd'
            if state.get('matched_destination_readers', {}).get(topic, 0) < 1:
                raise RuntimeError('AWSIM hazard command reader was not matched')
            if state.get('forwarded', {}).get(topic, {}).get('count', 0) < 3:
                raise RuntimeError('Too few hazard commands crossed the bridge')
        report["status"] = "passed"
        print('RELAY PASS-THROUGH: all inventory targets crossed the relay and the endpoint graph shows no bypass; '
              'latency budget review still required'
              if args.relay else
              'CAMERA ISOLATION DIAGNOSTIC: startup observed; image drops/queue metrics require review; not a baseline'
              if args.isolate_camera else
              "AUTOWARE STARTUP PASS: stack graph and live inputs observed; driving readiness is NOT verified"
              if args.autoware else
              "TRANSPORT SUSTAINED PASS: two receivers completed the full window; no observed TCP write abandonment"
              if args.sustained else
              "COMMAND CONSUMPTION PASS: hazard status followed disable-enable-disable; vehicle remained stationary"
              if args.command_consumption else
              "BRIDGE PASS: two UDP receiver processes received clock/LiDAR; reverse canary reached TCP domain", flush=True)
        return 0
    except (Exception, KeyboardInterrupt) as error:
        report.update(status="failed", error=str(error))
        if args.sustained and (directory / 'Player.log').exists():
            try:
                text = (directory / 'Player.log').read_text(encoding='utf-8', errors='replace')
                report['active_window_tcp_write_errors'] = [line for line in text.splitlines()
                                                           if 'tcp abandoning write' in line.lower()]
            except OSError as log_error:
                report['player_log_read_error'] = str(log_error)
        print("BRIDGE FAILED: " + str(error), flush=True)
        return 1
    finally:
        if reader:
            reader.close()
        for name in sorted(processes, key=lambda item: item != "autoware"):
            process = processes[name]
            if process.poll() is None:
                script = ('controlled_engagement.py' if name == 'controlled_engagement' else 'engagement_readiness.py' if name == 'engagement_readiness' else 'command_probe.py' if name == 'command_probe' else 'route_check.py' if name == 'route_check' else 'p104_interface_probe.py' if name == 'p104' else 'relay.py' if name == 'relay' else "supervisor.py" if name == "autoware"
                          else "bridge.py" if name == "bridge" else "probe.py")
                signal_ros(script, "TERM")
                try:
                    process.wait(timeout=35 if name == "autoware" else 20 if name == 'bridge' and args.isolate_camera else 8)
                except subprocess.TimeoutExpired:
                    signal_ros(script, "KILL")
                    process.terminate()
                    process.wait()
        if 'route_check' in processes:
            copy_out('route-acceptance.json', required=False)
            try:
                route = json.loads((directory/'route-acceptance.json').read_text())
                report['route_requested'] = route.get('route_requested', False)
            except (OSError, ValueError):
                pass
        if args.engagement_readiness and 'engagement_readiness' in processes:
            copy_out('engagement-readiness.json', required=False)
        if args.controlled_engagement and 'controlled_engagement' in processes:
            copy_out(('emergency-brake-validation.json' if args.emergency_stop_validation
                      else 'controlled-engagement.json'), required=False)
        if args.route_completion and 'route_completion' in processes:
            copy_out('route-completion.json', required=False)
            if args.baseline_evidence and copy_out('baseline-evidence.json', required=False) != 0:
                report['baseline_evidence_export_error'] = 'active-window evidence file unavailable'
        if args.relay and 'relay' in processes:
            copy_out('relay.json', required=False)
        if args.autoware and "autoware" in processes:
            copy_out('p104-interfaces.json', required=False)
            copy_out('p104-timestamps.jsonl', required=False)
            copy_out("startup.json", required=False)
            copy_out("autoware-stack.log", required=False)
            copy_out("bridge.json", required=False)
        if args.isolate_camera and 'bridge' in processes:
            copy_out('camera-worker.json', required=False)
            copy_out('camera-worker.teardown.log', required=False)
        if args.command_consumption and 'command_probe' in processes:
            copy_out('command-consumption.json', required=False)
            copy_out('bridge.json', required=False)
        if args.sustained and 'bridge' in processes:
            copy_out('bridge.json', required=False)
            for name in ('receiver1.json', 'receiver2.json'):
                copy_out(name, required=False)
        if (args.autoware and 'autoware' in processes) or (args.sustained and 'receiver1' in processes):
            try:
                copied = [copy_out(name, required=False) for name in
                          ("bridge-timestamps.jsonl", "observer-timestamps.jsonl")]
                if any(code != 0 for code in copied):
                    raise RuntimeError('Timestamp trace export incomplete')
                analysis = analyze_session(directory)
                report['timestamp_analysis_status'] = analysis['status']
                print('TIMESTAMP ANALYSIS: ' + analysis['status']
                      + '; see timestamp-analysis.json (callback intervals, not end-to-end latency)', flush=True)
            except Exception as error:
                report['timestamp_analysis_status'] = 'unavailable'
                report['timestamp_analysis_error'] = str(error)
                print('TIMESTAMP ANALYSIS UNAVAILABLE: ' + str(error), flush=True)
        if player and player.poll() is None:
            player.terminate()
            player.wait()
            report["player_stopped_by_check"] = True
        for log in files:
            log.close()
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        (directory / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        if args.controlled_engagement and report.get('status') == 'failed':
            command = [sys.executable, str(ROOT/'scripts/collect_platform_diagnostics.py'),
                       '--distro', args.distro, '--run-directory', str(directory)]
            print('CONTROLLED FAILURE DIAGNOSTICS: ' + subprocess.list2cmdline(command), flush=True)
            try:
                diagnostics = subprocess.run(command, capture_output=True, text=True, encoding='utf-8',
                                             errors='replace', timeout=150)
                report['automatic_platform_diagnostics'] = {
                    'returncode': diagnostics.returncode, 'stdout': diagnostics.stdout,
                    'stderr': diagnostics.stderr,
                }
                print(diagnostics.stdout, end='', flush=True)
            except (OSError, subprocess.TimeoutExpired) as error:
                report['automatic_platform_diagnostics'] = {'error': str(error)}
            (directory / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("Bridge evidence: " + str(directory), flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
