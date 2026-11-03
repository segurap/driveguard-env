"""CPU-only ROS image-publisher lifecycle diagnostic; no AWSIM or Autoware launch."""

import argparse
from array import array
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def inside(session):
    from camera_publish_worker import CameraProcess
    from rclpy.serialization import serialize_message
    from sensor_msgs.msg import Image

    routes = json.loads((session / 'routes.json').read_text())['routes']
    original = next(route for route in routes if route['direction'] == 'to_local' and route['type'] == 'sensor_msgs/msg/Image')
    route = dict(original, topic='/driveguard/diagnostics/camera_lifecycle/image_raw')
    report = {'status': 'running', 'cases': [], 'scope': 'Idle, tiny image and 1920x1080 RGB diagnostic image; no inference or simulator',
              'source_route': original, 'diagnostic_route': route}
    for name in ('idle', 'one-frame', 'large-frame'):
        print('LIFECYCLE START: ' + name, flush=True)
        directory = session / name
        directory.mkdir()
        worker = None
        error = None
        try:
            worker = CameraProcess([route], 43, 'file://' + str(session / 'udp.xml'), directory / 'camera-worker.json')
            worker.wait_ready()
            if name != 'idle':
                image = Image()
                image.header.frame_id = 'driveguard_diagnostic_camera'
                image.height, image.width = (1080, 1920) if name == 'large-frame' else (2, 2)
                image.step = image.width * 3
                image.encoding = 'rgb8'
                image.data = array('B', [0]) * (image.height * image.step)
                if not worker.submit(route['topic'], serialize_message(image)):
                    raise RuntimeError('Empty lifecycle queue rejected its only sample')
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    state = worker.snapshot()
                    if sum(v['count'] for v in state['worker'].get('forwarded', {}).values()) == 1:
                        break
                    if not state['process_alive']:
                        raise RuntimeError('Image worker exited before publishing the diagnostic sample')
                    time.sleep(0.05)
                else:
                    raise RuntimeError('Diagnostic image publication deadline exceeded')
        except Exception as exception:
            error = str(exception)
        finally:
            if worker:
                worker.close(observe=5)  # Late observation is evidence only; acceptance remains two seconds.
                state = worker.snapshot()
            else:
                state = {}
            passed = (error is None and not state.get('process_alive', True)
                      and not state.get('grace_exceeded', True)
                      and not (state.get('exit_observation') or {}).get('thread_alive', False)
                      and not state.get('forced_termination', True) and state.get('exitcode') == 0
                      and state.get('worker', {}).get('status') == 'stopped')
            report['cases'].append({'name': name, 'status': 'passed' if passed else 'failed',
                                    'error': error, 'camera': state})
            print('LIFECYCLE RESULT: ' + name + ' ' + report['cases'][-1]['status']
                  + ' phase_at_deadline=' + str(state.get('phase_at_deadline'))
                  + ' phase_at_force=' + str(state.get('phase_at_force')), flush=True)
            (session / 'lifecycle.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        if state.get('process_alive'):
            break
    report['status'] = 'passed' if len(report['cases']) == 3 and all(
        case['status'] == 'passed' for case in report['cases']) else 'failed'
    (session / 'lifecycle.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return 0 if report['status'] == 'passed' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--distro', default='Ubuntu-22.04')
    parser.add_argument('--session', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.session:
        return inside(args.session)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    directory = ROOT / 'artifacts/phase1' / ('camera-worker-lifecycle-' + stamp)
    directory.mkdir(parents=True)
    remote = '/tmp/driveguard-worker-lifecycle-' + stamp
    wsl = ['wsl.exe', '-d', args.distro, '-u', 'root', '--exec']
    docker = wsl + ['docker']
    report = {'status': 'starting', 'commands': [], 'settings_changed': False,
              'scope': 'Starts existing dev container if needed; CPU-only diagnostic publisher, no application topics'}
    remote_ready, exported = False, False
    linux_root = None

    def run(command, capture=False, check=True, timeout=60):
        command = list(map(str, command))
        print('COMMAND: ' + subprocess.list2cmdline(command), flush=True)
        value = subprocess.run(command, capture_output=capture, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        report['commands'].append({'command': command, 'returncode': value.returncode})
        if capture and value.stderr:
            print(value.stderr, flush=True)
        if check and value.returncode:
            raise RuntimeError('Command exited ' + str(value.returncode))
        return value

    try:
        linux_root = run(wsl + ['wslpath', '-a', ROOT.as_posix()], capture=True).stdout.strip()
        if not linux_root.startswith('/'):
            raise RuntimeError('Could not resolve repository path in WSL')
        run(docker + ['start', 'driveguard-dev'])
        active = run(docker + ['exec', 'driveguard-dev', 'pgrep', '-f',
                              '[r]os2 launch autoware_launch|^python3 -u /tmp/driveguard-bridge-'], check=False)
        if active.returncode != 1:
            raise RuntimeError('Stop the existing stack/bridge session before the isolated lifecycle check')
        run(docker + ['exec', 'driveguard-dev', 'mkdir', '-p', remote])
        remote_ready = True
        inputs = {'check.py': Path(__file__), 'camera_publish_worker.py': ROOT / 'scripts/camera_publish_worker.py',
                  'process_exit_observer.py': ROOT / 'scripts/process_exit_observer.py',
                  'udp.xml': ROOT / 'config/dds/autoware-local.xml',
                  'routes.json': ROOT / 'config/dds/windows-bridge-routes.json'}
        report['input_sha256'] = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in inputs.items()}
        for name, path in inputs.items():
            source = linux_root + '/' + path.resolve().relative_to(ROOT).as_posix()
            run(docker + ['cp', source, 'driveguard-dev:' + remote + '/' + name])
        shell = ('set -e; source /opt/ros/humble/setup.bash; source /home/dev/autoware/install/setup.bash; '
                 'exec python3 -u ' + shlex.quote(remote + '/check.py') + ' --session ' + shlex.quote(remote))
        result = run(docker + ['exec', '-e', 'RMW_IMPLEMENTATION=rmw_cyclonedds_cpp', '-e', 'ROS_LOCALHOST_ONLY=0',
                               'driveguard-dev', 'bash', '-c', shell], check=False, timeout=120)
        destination = linux_root + '/' + directory.relative_to(ROOT).as_posix()
        run(docker + ['cp', 'driveguard-dev:' + remote + '/.', destination])
        exported = True
        lifecycle = json.loads((directory / 'lifecycle.json').read_text(encoding='utf-8'))
        report['status'] = 'passed' if result.returncode == 0 and lifecycle['status'] == 'passed' else 'failed'
        print('CAMERA LIFECYCLE: ' + report['status'] + '; inspect teardown phases/logs', flush=True)
        return 0 if report['status'] == 'passed' else 1
    except Exception as error:
        report.update(status='failed', error=str(error))
        print('CAMERA LIFECYCLE FAILED: ' + str(error), flush=True)
        return 1
    finally:
        if remote_ready and not exported:
            try:
                destination = linux_root + '/' + directory.relative_to(ROOT).as_posix()
                value = run(docker + ['cp', 'driveguard-dev:' + remote + '/.', destination], check=False)
                report['partial_export_returncode'] = value.returncode
            except Exception as error:
                report['partial_export_error'] = str(error)
        (directory / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print('Lifecycle evidence: ' + str(directory), flush=True)


if __name__ == '__main__':
    raise SystemExit(main())
