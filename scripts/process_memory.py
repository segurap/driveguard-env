"""Read-only memory snapshots for explicitly recorded experiment processes."""

from pathlib import Path
import time

from process_exit_observer import parse_stat

MEMORY_FIELDS = ('VmRSS', 'VmSwap', 'VmHWM', 'RssAnon', 'RssFile', 'RssShmem')


def parse_status(text):
    values = {key + '_kib': None for key in MEMORY_FIELDS}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[0].rstrip(':') in MEMORY_FIELDS and fields[2] == 'kB':
            try:
                value = int(fields[1])
                if value >= 0:
                    values[fields[0][:-1] + '_kib'] = value
            except ValueError:
                continue
    return values


def collect_process_memory(identities, roles=None, proc_root=Path('/proc')):
    result = {'started_monotonic': time.monotonic(), 'processes': [], 'unavailable': [],
              'scope': 'Only recorded session PIDs, checked against start ticks before/after reads. '
                       'RSS includes shared pages; do not sum it as unique physical memory. '
                       'VmSwap does not include all shared-memory swap. No allocation profiling.'}
    for pid, expected in dict(identities).items():
        directory = proc_root / str(pid)
        try:
            before = parse_stat((directory / 'stat').read_text())
            if before['start_ticks'] != str(expected):
                raise ValueError('pid_reused_before_read')
            values = parse_status((directory / 'status').read_text())
            command = (directory / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')[:500]
            after = parse_stat((directory / 'stat').read_text())
            if after['start_ticks'] != str(expected):
                raise ValueError('pid_reused_during_read')
            if values['VmRSS_kib'] is None:
                raise ValueError('resident_memory_unavailable')
            result['processes'].append(dict(values, pid=pid, start_ticks=str(expected),
                                            role=(roles or {}).get(pid, 'autoware_descendant'), command=command))
        except (OSError, ValueError, IndexError) as error:
            result['unavailable'].append({'pid': pid, 'error': str(error)})
    result['finished_monotonic'] = time.monotonic()
    return result


def summarize_process_memory(resources):
    peaks = {}
    samples = 0
    for resource in resources:
        snapshot = resource.get('process_memory')
        if snapshot is None:
            continue
        samples += 1
        for row in snapshot['processes']:
            key = (row['pid'], row['start_ticks'])
            value = peaks.setdefault(key, {'pid': row['pid'], 'start_ticks': row['start_ticks'],
                                           'role': row['role'], 'command': row['command'],
                                           'peak_rss_kib': 0, 'peak_swap_kib': None})
            value['peak_rss_kib'] = max(value['peak_rss_kib'], row['VmRSS_kib'])
            if row['VmSwap_kib'] is not None:
                value['peak_swap_kib'] = max(value['peak_swap_kib'] or 0, row['VmSwap_kib'])
    return {'status': 'analyzed' if peaks else 'no_process_records' if samples else 'not_recorded',
            'snapshots': samples, 'process_identities': len(peaks),
            'largest_rss': sorted(peaks.values(), key=lambda row: row['peak_rss_kib'], reverse=True)[:10],
            'largest_swap': sorted((r for r in peaks.values() if r['peak_swap_kib'] is not None),
                                   key=lambda row: row['peak_swap_kib'], reverse=True)[:10],
            'scope': 'Per-process sampled peaks, grouped by PID and start ticks. Peaks can occur at different '
                     'times; shared RSS must not be summed. A component container may host multiple nodes.'}
