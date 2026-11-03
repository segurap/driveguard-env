"""Startup diagnostics and isolated sensor-overlay preparation; no stack launch.

Does not alter installed packages, WSL limits or firewall rules. Writes only evidence
and a candidate overlay in a fresh /tmp session; the overlay is not activated.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import shlex

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--distro', default='Ubuntu-22.04')
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    directory = ROOT / 'artifacts/phase1' / ('autoware-diagnostics-' + stamp)
    directory.mkdir(parents=True)
    wsl = ['wsl.exe', '-d', args.distro, '-u', 'root', '--exec']
    docker = wsl + ['docker']
    report = {'status': 'collecting', 'commands': [], 'packages': {}, 'firewall_changed': False,
              'scope': 'Diagnostics and isolated overlay preparation; stack is not started',
              'collected_utc': datetime.now(timezone.utc).isoformat()}

    def capture(command, optional=False):
        command = list(map(str, command))
        print('COMMAND: ' + subprocess.list2cmdline(command), flush=True)
        try:
            result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=40)
            value = {'command': command, 'returncode': result.returncode,
                     'stdout': result.stdout, 'stderr': result.stderr}
        except (OSError, subprocess.TimeoutExpired) as error:
            value = {'command': command, 'returncode': -1, 'stdout': '', 'error': str(error)}
        value['optional'] = optional
        report['commands'].append(value)
        return value

    try:
        kernel = capture(wsl + ['dmesg', '--ctime'])
        (directory / 'kernel.log').write_text(kernel['stdout'], encoding='utf-8')
        boots = capture(wsl + ['journalctl', '--list-boots', '--no-pager'], optional=True)
        (directory / 'journal-boots.log').write_text(boots['stdout'], encoding='utf-8')
        previous = capture(wsl + ['journalctl', '-k', '-b', '-1', '--no-pager'], optional=True)
        (directory / 'previous-boot-kernel.log').write_text(previous['stdout'], encoding='utf-8')
        excerpts = []
        report['oom_excerpt_lines_by_source'] = {}
        for name, result in [('current_boot', kernel), ('previous_boot', previous)]:
            lines = result['stdout'].splitlines()
            excerpt = set()
            for index, line in enumerate(lines):
                if any(marker in line.lower() for marker in ('out of memory', 'oom-kill', 'killed process', 'memory cgroup')):
                    excerpt.update(range(max(0, index - 3), min(len(lines), index + 6)))
            report['oom_excerpt_lines_by_source'][name] = len(excerpt) if result['returncode'] == 0 else None
            excerpts.extend('[' + name + '] ' + lines[i] for i in sorted(excerpt))
        (directory / 'oom-excerpt.log').write_text('\n'.join(excerpts), encoding='utf-8')
        report['kernel_read_returncode'] = kernel['returncode']
        report['kernel_oom_excerpt_lines'] = report['oom_excerpt_lines_by_source']['current_boot']
        report['kernel_coverage_note'] = 'Zero matches do not exclude a kill from another boot; check journal boot timestamps.'
        memory = capture(wsl + ['cat', '/proc/meminfo'])
        (directory / 'memory.txt').write_text(memory['stdout'], encoding='utf-8')
        capture(docker + ['inspect', '--format', '{{.Image}} {{.State.Status}}', 'driveguard-dev'])
        wsl_root = capture(wsl + ['wslpath', '-a', ROOT.as_posix()])['stdout'].strip()
        if not wsl_root.startswith('/'):
            raise RuntimeError('Could not resolve repository path in WSL')
        remote = '/tmp/driveguard-diagnostics-' + stamp
        # docker cp preserves nested install symlinks. Dereference inside Linux first,
        # then export regular files that can be read from Windows.
        export_code = (
            'import json, shutil, sys; from pathlib import Path; '
            'source=Path(sys.argv[1]); target=Path(sys.argv[2]); target.mkdir(parents=True); '
            'present=[name for name in ("launch", "config") if (source/name).is_dir()]; '
            '[shutil.copytree(source/name, target/name, symlinks=False) for name in present]; '
            'print(json.dumps({"copied": present, "absent_optional": '
            '[name for name in ("launch", "config") if name not in present]}))'
        )
        for package in ('awsim_sensor_kit_launch', 'common_sensor_launch', 'tier4_sensing_launch', 'autoware_launch'):
            shell = ('source /opt/ros/humble/setup.bash; source /home/dev/autoware/install/setup.bash; '
                     'ros2 pkg prefix --share ' + package)
            result = capture(docker + ['exec', 'driveguard-dev', 'bash', '-c', shell])
            share = result['stdout'].strip()
            report['packages'][package] = {'share': share, 'returncode': result['returncode']}
            if result['returncode'] or not share.startswith('/home/dev/autoware/install/') or '\n' in share:
                continue
            destination = directory / package
            destination.mkdir()
            exported = capture(docker + ['exec', 'driveguard-dev', 'python3', '-c', export_code, share, remote + '/' + package])
            if exported['returncode'] == 0:
                report['packages'][package]['export'] = json.loads(exported['stdout'])
                target_linux = wsl_root + '/' + destination.relative_to(ROOT).as_posix()
                capture(docker + ['cp', 'driveguard-dev:' + remote + '/' + package + '/.', target_linux])
        source_linux = wsl_root + '/scripts/prepare_simulator_overlay.py'
        capture(docker + ['cp', source_linux, 'driveguard-dev:' + remote + '/prepare_overlay.py'])
        shell = ('source /opt/ros/humble/setup.bash; source /home/dev/autoware/install/setup.bash; '
                 'exec python3 ' + shlex.quote(remote + '/prepare_overlay.py') + ' --session ' + shlex.quote(remote))
        overlay = capture(docker + ['exec', 'driveguard-dev', 'bash', '-c', shell])
        print(overlay['stdout'] + overlay.get('stderr', ''), flush=True)
        report['overlay_preparation_returncode'] = overlay['returncode']
        if overlay['returncode'] == 0:
            for source, target in [('sensor-overlay.json', 'sensor-overlay.json'),
                                   ('sensor-overlay/share/common_sensor_launch/launch/nebula_node_container.launch.py',
                                    'nebula_node_container.simulator.launch.py'),
                                   ('sensor-overlay/share/awsim_sensor_kit_launch/launch/lidar.launch.xml',
                                    'lidar.simulator.launch.xml')]:
                target_linux = wsl_root + '/' + (directory / target).relative_to(ROOT).as_posix()
                capture(docker + ['cp', 'driveguard-dev:' + remote + '/' + source, target_linux])
        report['unavailable_commands'] = sum(item['returncode'] != 0 and not item['optional'] for item in report['commands'])
        report['status'] = 'collected_with_errors' if report['unavailable_commands'] else 'collected'
        print('Diagnostics: ' + report['status'] + '. Kernel OOM excerpt lines: '
              + str(report['kernel_oom_excerpt_lines']), flush=True)
        return 0
    except Exception as error:
        report.update(status='failed', error=str(error))
        print('Diagnostic collection failed: ' + str(error), flush=True)
        return 1
    finally:
        (directory / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print('Diagnostic evidence: ' + str(directory), flush=True)


if __name__ == '__main__':
    raise SystemExit(main())
