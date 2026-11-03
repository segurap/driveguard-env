"""Read-only platform-log export for a selected DriveGuard run's UTC window.

Starts no simulator/container/Autoware. WSL may start to read retained journals.
Does not enable logs, clear logs, restart WSL, or alter system/resource settings.
"""

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def run_window(directory, report):
    directory = Path(directory).resolve()
    if not directory.is_relative_to(ROOT / 'artifacts/phase1'):
        raise ValueError('Select a run under this repository\'s artifacts/phase1 directory')
    match = re.fullmatch(r'autoware-bridge-(\d{8}T\d{12}Z)', directory.name)
    if not match:
        raise ValueError('Expected an autoware-bridge-<UTC timestamp> run directory')
    start = datetime.strptime(match[1], '%Y%m%dT%H%M%S%fZ').replace(tzinfo=timezone.utc)
    end = datetime.fromisoformat(report['finished_utc'].replace('Z', '+00:00'))
    if end.tzinfo is None or not timedelta(0) <= end - start <= timedelta(hours=2):
        raise ValueError('Run must have an ordered, timezone-aware window no longer than two hours')
    return start - timedelta(minutes=1), end.astimezone(timezone.utc) + timedelta(minutes=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-directory', type=Path, required=True)
    parser.add_argument('--distro', default='Ubuntu-22.04')
    args = parser.parse_args()
    source = (ROOT / args.run_directory).resolve()
    # Validate containment before reading a selected report.
    if not source.is_relative_to(ROOT / 'artifacts/phase1'):
        parser.error('--run-directory must be inside artifacts/phase1')
    previous = json.loads((source / 'report.json').read_text(encoding='utf-8-sig'))
    start, end = run_window(source, previous)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output = ROOT / 'artifacts/phase1' / ('platform-diagnostics-' + stamp)
    output.mkdir(parents=True)
    report = {'status': 'collecting', 'source_run': source.name, 'start_utc': start.isoformat(),
              'end_utc': end.isoformat(), 'commands': [], 'system_settings_changed': False,
              'kernel_retention_coverage': 'Not inferred; compare retained boot ranges with the requested UTC window',
              'scope': 'Retained platform log evidence; not a GPU-reset/OOM diagnosis or proof of absence'}

    def capture(command, name):
        command = list(map(str, command))
        print('COMMAND: ' + subprocess.list2cmdline(command), flush=True)
        try:
            value = subprocess.run(command, capture_output=True, text=True, encoding='utf-8',
                                   errors='replace', timeout=60)
            result = {'command': command, 'returncode': value.returncode,
                      'stdout': value.stdout, 'stderr': value.stderr}
        except (OSError, subprocess.TimeoutExpired) as error:
            result = {'command': command, 'returncode': -1, 'stdout': '', 'error': str(error)}
        report['commands'].append(result)
        (output / name).write_text(result['stdout'], encoding='utf-8')
        return result

    try:
        print('PLATFORM WINDOW: ' + start.isoformat() + ' through ' + end.isoformat(), flush=True)
        windows = capture(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                           ROOT / 'host/collect-windows-platform-events.ps1', '-StartUtc', start.isoformat(),
                           '-EndUtc', end.isoformat(), '-OutputDirectory', output], 'windows-query.log')
        print(windows['stdout'], end='', flush=True)
        wsl = ['wsl.exe', '-d', args.distro, '-u', 'root', '--exec']
        capture(wsl + ['journalctl', '--list-boots', '--utc', '--no-pager'], 'wsl-journal-boots.log')
        # -k would imply the current boot. Use the transport field across retained boots.
        kernel = capture(wsl + ['journalctl', '_TRANSPORT=kernel', '--since', start.strftime('%Y-%m-%d %H:%M:%S.%f UTC'),
                                '--until', end.strftime('%Y-%m-%d %H:%M:%S.%f UTC'), '--utc', '--no-pager',
                                '--output=short-iso-precise'], 'wsl-kernel-window.log')
        lines = kernel['stdout'].splitlines()
        selected = set()
        for index, line in enumerate(lines):
            if re.search(r'out of memory|oom-kill|killed process|page allocation failure|memory cgroup|kswapd|'
                         r'dxg|nvrm|xid|segfault|gpu|hung task|blocked for more', line, re.I):
                selected.update(range(max(0, index - 2), min(len(lines), index + 4)))
        (output / 'wsl-kernel-excerpt.log').write_text('\n'.join(lines[i] for i in sorted(selected)), encoding='utf-8')
        journal_missing = 'no journal files' in kernel.get('stderr', '').lower()
        report['kernel_query_status'] = ('unavailable' if kernel['returncode'] or journal_missing else
                                         'empty_window' if not lines or '-- No entries --' in kernel['stdout'] else 'queried')
        report['kernel_excerpt_lines'] = len(selected)
        report['status'] = 'partial' if journal_missing or any(row['returncode'] for row in report['commands']) else 'collected'
        if (output / 'windows-events.json').exists():
            events = json.loads((output / 'windows-events.json').read_text(encoding='utf-8-sig'))
            report['windows_query_status'] = events['status']
            if events['status'] != 'collected':
                report['status'] = 'partial'
        else:
            report['status'] = 'partial'
            report['windows_query_status'] = 'output_unavailable'
        print('PLATFORM DIAGNOSTICS: ' + report['status'] + '; kernel query=' + report['kernel_query_status'], flush=True)
        print('KERNEL WINDOW: ' + str(len(selected)) + ' keyword/context lines; retained coverage still needs review', flush=True)
        return 0 if report['status'] == 'collected' else 1
    except Exception as error:
        report.update(status='failed', error=str(error))
        print('PLATFORM DIAGNOSTICS FAILED: ' + str(error), flush=True)
        return 1
    finally:
        (output / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print('Platform evidence: ' + str(output), flush=True)


if __name__ == '__main__':
    raise SystemExit(main())
