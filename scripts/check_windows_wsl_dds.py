"""Configure isolated DDS peers and check Windows AWSIM -> WSL/container delivery."""

import argparse
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def run(command, capture=False, check=True):
    command = list(map(str, command))
    print("COMMAND: " + subprocess.list2cmdline(command), flush=True)
    result = subprocess.run(command, stdout=subprocess.PIPE if capture else None,
                            text=True, encoding="utf-8", errors="replace", check=check)
    return result.stdout.strip() if capture else result.returncode


def configuration(path, address, peer, trace=None, transport="udp", port=-1):
    root = ET.Element("CycloneDDS", xmlns="https://cdds.io/config")
    domain = ET.SubElement(root, "Domain", Id="42")
    general = ET.SubElement(domain, "General")
    interfaces = ET.SubElement(general, "Interfaces")
    ET.SubElement(interfaces, "NetworkInterface", address=address)
    ET.SubElement(general, "Transport").text = transport
    ET.SubElement(general, "AllowMulticast").text = "false"
    ET.SubElement(general, "MaxMessageSize").text = "65500B" if transport == "tcp" else "1400B"
    ET.SubElement(general, "FragmentSize").text = "32768B" if transport == "tcp" else "1280B"
    discovery = ET.SubElement(domain, "Discovery")
    ET.SubElement(discovery, "ParticipantIndex").text = "auto"
    ET.SubElement(discovery, "MaxAutoParticipantIndex").text = "20"
    if peer:
        ET.SubElement(ET.SubElement(discovery, "Peers"), "Peer", Address=peer)
    if transport == "tcp":
        tcp = ET.SubElement(domain, "TCP")
        ET.SubElement(tcp, "Port").text = str(port)
        ET.SubElement(tcp, "AlwaysUsePeeraddrForUnicast").text = "true"
    if trace:
        tracing = ET.SubElement(domain, "Tracing")
        ET.SubElement(tracing, "Verbosity").text = "config"
        ET.SubElement(tracing, "OutputFile").text = str(trace)
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-manifest", type=Path, required=True)
    parser.add_argument("--distro", default="Ubuntu-22.04")
    parser.add_argument("--seconds", type=int, default=100)
    parser.add_argument("--transport", choices=("tcp", "udp"), default="tcp")
    parser.add_argument("--sustained", action="store_true")
    parser.add_argument('--payload-metadata', action='store_true')
    parser.add_argument('--truth-candidates', action='store_true', help='Direct P1-05 numeric candidate capture')
    parser.add_argument('--truth-exporter', action='store_true', help='Experimental independent exporter capture')
    parser.add_argument('--truth-qualification', action='store_true', help='Opt-in controlled simulated physics fixture')
    parser.add_argument('--visible', action='store_true', help='Open the player window during the bounded check')
    parser.add_argument("--max-silence", type=float, default=5.0)
    args = parser.parse_args()
    if args.truth_qualification and not args.truth_exporter:
        parser.error('--truth-qualification requires --truth-exporter')
    if args.truth_candidates and (args.payload_metadata or args.sustained):
        parser.error('--truth-candidates is a separate receive-only capture mode')
    if args.truth_exporter and (args.truth_candidates or args.payload_metadata or args.sustained):
        parser.error('--truth-exporter is a separate receive-only capture mode')
    if not 15 <= args.seconds <= 300:
        parser.error("--seconds must be between 15 and 300")
    if args.max_silence <= 0:
        parser.error("--max-silence must be positive")
    active = run(["powershell.exe", "-NoProfile", "-Command",
                  "@(Get-Process -Name AWSIM -ErrorAction SilentlyContinue).Count"], capture=True)
    if active != "0":
        raise RuntimeError("An AWSIM player is already running. Close it before this bounded test.")
    manifest = json.loads(args.build_manifest.read_text(encoding="utf-8-sig"))
    if args.truth_exporter and not manifest.get('experimental_truth_exporter'):
        raise RuntimeError('Truth-exporter capture requires the separate experimental player manifest')
    executable = Path(manifest["executable"])
    if hashlib.sha256(executable.read_bytes()).hexdigest().upper() != manifest["executable_sha256"].upper():
        raise RuntimeError("Player checksum mismatch")
    for assembly in manifest.get('managed_assemblies', []):
        path = (executable.parent / assembly['path']).resolve()
        if not path.is_relative_to(executable.parent.resolve()) or hashlib.sha256(path.read_bytes()).hexdigest().upper() != assembly['sha256'].upper():
            raise RuntimeError('Managed assembly identity mismatch')
    wsl = ["wsl.exe", "-d", args.distro, "-u", "root", "--exec"]
    docker = wsl + ["docker"]
    wsl_root = run(wsl + ["wslpath", "-a", ROOT.as_posix()], capture=True)

    def linux_path(path):
        return wsl_root + "/" + path.resolve().relative_to(ROOT).as_posix()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory = ROOT / "artifacts/phase1" / ("windows-wsl-dds-" + stamp)
    directory.mkdir(parents=True)
    report = {"status": "starting", "domain": 42, "directory": str(directory), "transport": args.transport,
              "firewall_changed": False, "mode": "sustained" if args.sustained else "startup",
              "requested_seconds": args.seconds, "max_silence_seconds": args.max_silence,
              "build_manifest": str(args.build_manifest.resolve()), "executable": str(executable),
              "executable_sha256": manifest["executable_sha256"], "source_commit": manifest["source_commit"]}
    player = None
    receiver = None
    native_log = None
    player_reader = None
    receiver_reader = None
    container_dir = None
    try:
        print("DDS STEP: discover WSL route and actual addresses", flush=True)
        routes = json.loads(run(wsl + ["ip", "-j", "route"], capture=True))
        route = next(item for item in routes if item.get("dst") == "default")
        windows_ip = str(ipaddress.IPv4Address(route["gateway"]))
        interfaces = json.loads(run(wsl + ["ip", "-j", "-4", "address", "show", "dev", route["dev"]], capture=True))
        linux_ip = str(ipaddress.IPv4Address(interfaces[0]["addr_info"][0]["local"]))
        report.update(windows_ip=windows_ip, wsl_ip=linux_ip)
        windows_xml = directory / "windows-cyclonedds.xml"
        linux_xml = directory / "linux-cyclonedds.xml"
        if args.transport == "tcp":
            configuration(windows_xml, "127.0.0.1", "127.0.0.1:19542", directory / "windows-dds.log", "tcp")
            configuration(linux_xml, "127.0.0.1", None, transport="tcp", port=19542)
            print("DDS peers: Windows TCP client -> localhost:19542 -> WSL TCP receiver; firewall unchanged", flush=True)
        else:
            configuration(windows_xml, windows_ip, linux_ip, directory / "windows-dds.log")
            configuration(linux_xml, linux_ip, windows_ip)
            print(f"DDS peers: Windows {windows_ip} <-> WSL {linux_ip}, domain 42, unicast UDP", flush=True)
        run(docker + ["start", "driveguard-dev"])
        if (args.truth_candidates or args.truth_exporter) and run(docker + ['exec', 'driveguard-dev', 'pgrep', '-f',
                '[r]os2 launch autoware_launch|^python3 -u /tmp/driveguard-bridge-'], check=False) == 0:
            raise RuntimeError('Stop the existing Autoware/bridge session before direct candidate capture')
        container_dir = "/tmp/driveguard-dds-" + stamp
        run(docker + ["exec", "driveguard-dev", "mkdir", "-p", container_dir])
        run(docker + ["cp", linux_path(linux_xml), "driveguard-dev:" + container_dir + "/cyclonedds.xml"])
        probe = ROOT / 'scripts' / ('probe_simulator_truth.py' if args.truth_exporter else
                                   'probe_truth_candidates.py' if args.truth_candidates else 'probe_simulator_topics.py')
        run(docker + ["cp", linux_path(probe), "driveguard-dev:" + container_dir + "/probe.py"])
        report['receiver_sha256'] = hashlib.sha256(probe.read_bytes()).hexdigest()
        if args.truth_exporter:
            contract = ROOT / 'scripts/truth_contract.py'
            run(docker + ['cp', linux_path(contract), 'driveguard-dev:' + container_dir + '/truth_contract.py'])
            report['truth_contract_sha256'] = hashlib.sha256(contract.read_bytes()).hexdigest()
        report['capture_mode'] = 'p105_candidate_capture' if args.truth_candidates else 'dds'
        if args.truth_exporter:
            report['capture_mode'] = 'p105_exporter_capture'
        shell = ("source /opt/ros/humble/setup.bash; "
                 + ('source /home/dev/autoware/install/setup.bash; ' if args.truth_candidates else '')
                 + "python3 " + shlex.quote(container_dir + "/probe.py")
                 + " --seconds " + str(args.seconds) + " --output " + shlex.quote(container_dir + "/topics.json")
                 + (' --payload-metadata' if args.payload_metadata else ''))
        if args.truth_qualification:
            shell += ' --qualification'
            report['capture_mode'] = 'p105_physics_qualification_capture'
        if args.sustained:
            shell += " --sustained --max-silence " + str(args.max_silence)
        receiver_command = docker + ["exec", "-e", "ROS_DOMAIN_ID=42", "-e", "ROS_LOCALHOST_ONLY=0",
            "-e", "RMW_IMPLEMENTATION=rmw_cyclonedds_cpp", "-e", "CYCLONEDDS_URI=file://" + container_dir + "/cyclonedds.xml",
            "driveguard-dev", "bash", "-c", shell]
        print("DDS STEP: start container receiver and Windows player", flush=True)
        with (directory / "receiver.log").open("w", encoding="utf-8") as receiver_log:
            receiver = subprocess.Popen(receiver_command, stdout=receiver_log, stderr=subprocess.STDOUT)
            receiver_reader = (directory / "receiver.log").open(encoding="utf-8", errors="replace")
            environment = os.environ.copy()
            environment.update(ROS_DOMAIN_ID="42", ROS_LOCALHOST_ONLY="0", RMW_IMPLEMENTATION="rmw_cyclonedds_cpp",
                               CYCLONEDDS_URI=windows_xml.as_posix())
            player_command = [str(executable), *([] if args.visible else ['-batchmode']), "-screen-width", "1280", "-screen-height", "720",
                              "-logFile", str(directory / "Player.log")]
            if args.visible:
                player_command += ['-screen-fullscreen', '0']
            if args.truth_qualification:
                player_command += ['--driveguard-truth-qualification']
            print("COMMAND: " + subprocess.list2cmdline(player_command), flush=True)
            native_log = (directory / "native.log").open("w", encoding="utf-8")
            player = subprocess.Popen(player_command, env=environment, creationflags=subprocess.CREATE_NO_WINDOW,
                                      stdout=native_log, stderr=subprocess.STDOUT)
            report["player_pid"] = player.pid
            deadline = time.monotonic() + args.seconds + 20
            while receiver.poll() is None and time.monotonic() < deadline:
                if player.poll() is not None:
                    raise RuntimeError("Windows player exited before sensor verification")
                if player_reader is None and (directory / "Player.log").exists():
                    player_reader = (directory / "Player.log").open(encoding="utf-8", errors="replace")
                if player_reader:
                    chunk = player_reader.read(65536)
                    if any(marker in chunk for marker in ("RuntimeError:", "RGLException:", "NullReferenceException:")):
                        raise RuntimeError("Windows player ROS initialization failed; inspect native.log and Player.log")
                receiver_output = receiver_reader.read(8192)
                if receiver_output:
                    print(receiver_output, end="", flush=True)
                print('P1-05 STEP: exercising bounded physics qualification cases' if args.truth_qualification else
                      'P1-05 STEP: waiting for 30 independent exporter heartbeats' if args.truth_exporter else
                      'P1-05 STEP: collecting position/velocity candidate samples' if args.truth_candidates else
                      "DDS STEP: observing sustained clock/LiDAR delivery" if args.sustained else
                      "DDS STEP: waiting for clock advancement and three nonempty LiDAR samples", flush=True)
                time.sleep(5)
            if receiver.poll() is None:
                raise RuntimeError("Receiver deadline exceeded")
        run(docker + ["cp", "driveguard-dev:" + container_dir + "/topics.json", linux_path(directory / "topics.json")])
        if receiver.returncode != 0:
            raise RuntimeError("No verified cross-host sensor delivery; inspect receiver.log and Player.log")
        topics = json.loads((directory / "topics.json").read_text(encoding="utf-8"))
        if topics.get("status") != "passed":
            raise RuntimeError("Receiver evidence did not pass clock and LiDAR criteria")
        if args.truth_qualification:
            run([sys.executable, ROOT / 'scripts/review_truth_qualification.py', '--run-directory', directory])
        report["status"] = "passed"
        if args.truth_candidates or args.truth_exporter:
            print('P1-05 capture passed; complete independent truth still unqualified', flush=True)
            return 0
        print("DDS PASS: sustained clock/LiDAR liveness criteria met" if args.sustained else
              "DDS PASS: advancing clock and nonempty LiDAR received inside container", flush=True)
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        report.update(status="failed", error=str(error))
        print("DDS FAILED: " + str(error), flush=True)
        return 1
    finally:
        if player and player.poll() is None:
            player.terminate()
            player.wait()
            report["player_stopped"] = True
        if player_reader:
            player_reader.close()
        if receiver_reader:
            receiver_reader.close()
        if native_log:
            native_log.close()
        if receiver and receiver.poll() is None:
            run(docker + ["exec", "driveguard-dev", "pkill", "-TERM", "-f", "^python3 " + container_dir + "/probe.py"],
                check=False)
            receiver.terminate()
            receiver.wait()
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        (directory / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("DDS evidence: " + str(directory), flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
