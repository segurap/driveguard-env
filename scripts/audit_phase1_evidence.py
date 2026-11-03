"""Offline Phase 1 audit; never launches simulation or grants scoring readiness."""

import argparse
import hashlib
import json
from pathlib import Path
from process_memory import summarize_process_memory

IMU = '/sensing/imu/tamagawa/imu_raw'


def samples(path):
    with path.open(encoding='utf-8') as stream:
        return [row for line in stream if line.strip()
                if (row := json.loads(line)).get('kind') == 'sample']


def gap_evidence(source, observer):
    rows = sorted((r for r in observer if r['topic'] == IMU), key=lambda r: r['received_monotonic'])
    if len(rows) < 2:
        return {'status': 'insufficient_samples'}
    before, after = max(zip(rows, rows[1:]),
                        key=lambda pair: pair[1]['received_monotonic'] - pair[0]['received_monotonic'])
    start, end = before['received_monotonic'], after['received_monotonic']
    counts = {topic: sum(r['topic'] == topic and start < r['received_monotonic'] < end for r in source)
              for topic in (IMU, '/clock')}
    return {'status': 'analyzed', 'start_monotonic': start, 'end_monotonic': end,
            'gap_seconds': end - start, 'source_samples_inside_gap': counts,
            'interpretation': 'Source reception continued' if counts[IMU] else 'No source IMU callbacks inside interval',
            'cause': 'unproven; callback scheduling, delivery and observer work require correlation'}


def memory_evidence(resources, close_started=None):
    rows = []
    skipped = 0
    for resource in resources:
        values = {}
        for line in (resource.get('memory') or '').splitlines():
            fields = line.split()
            if len(fields) >= 2 and fields[0] in ('MemTotal:', 'MemAvailable:', 'SwapTotal:', 'SwapFree:'):
                try:
                    values[fields[0][:-1]] = int(fields[1])
                except ValueError:
                    pass
        required = ('MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree')
        if (not all(key in values and values[key] >= 0 for key in required)
                or values['SwapFree'] > values['SwapTotal'] or values['MemAvailable'] > values['MemTotal']):
            skipped += 1
            continue
        rows.append({'start_monotonic': resource.get('collection_started_monotonic', resource.get('monotonic')),
                     'end_monotonic': resource.get('collection_finished_monotonic', resource.get('monotonic')),
                     'available_kib': values['MemAvailable'], 'total_kib': values['MemTotal'],
                     'swap_used_kib': values['SwapTotal'] - values['SwapFree']})
    rows.sort(key=lambda row: row['start_monotonic'] if row['start_monotonic'] is not None else float('inf'))
    result = {'status': 'analyzed' if rows else 'unavailable', 'valid_samples': len(rows),
              'skipped_samples': skipped, 'minimum_available_kib': min((r['available_kib'] for r in rows), default=None),
              'peak_swap_used_kib': max((r['swap_used_kib'] for r in rows), default=None),
              'first_sample': rows[0] if rows else None, 'last_sample': rows[-1] if rows else None,
              'close_started_monotonic': close_started,
              'scope': 'Retained WSL memory samples only; memory was read within each collection interval. '
                       'Low available memory and rising swap are an investigation lead, not an identified exit cause.'}
    ends = [r['end_monotonic'] for r in rows if r['end_monotonic'] is not None]
    result['gap_from_last_collection_end_to_close_seconds'] = (
        max(0, close_started - max(ends)) if ends and close_started is not None else None)
    result['collection_overlaps_close_start'] = (any(
        r['start_monotonic'] is not None and r['end_monotonic'] is not None
        and r['start_monotonic'] <= close_started <= r['end_monotonic'] for r in rows)
        if close_started is not None else None)
    return result


def audit(directory):
    source = samples(directory / 'bridge-timestamps.jsonl')
    observer = samples(directory / 'observer-timestamps.jsonl')
    metadata = []
    for name in ('bridge-timestamps.jsonl', 'observer-timestamps.jsonl'):
        with (directory / name).open(encoding='utf-8') as stream:
            metadata.append(json.loads(next(stream)))
    for key in ('boot_id', 'session'):
        if not metadata[0].get(key) or metadata[0][key] != metadata[1].get(key):
            raise ValueError('Cannot correlate traces from different or unknown ' + key)
    gap = gap_evidence(source, observer)
    startup = json.loads((directory / 'startup.json').read_text(encoding='utf-8'))
    gap['overlapping_resource_intervals'] = [
        {key: row.get(key) for key in ('collection_started_monotonic', 'collection_finished_monotonic', 'collection_seconds')}
        for row in startup.get('resources', [])
        if gap['status'] == 'analyzed'
        and row.get('collection_started_monotonic', float('inf')) < gap['end_monotonic']
        and row.get('collection_finished_monotonic', float('-inf')) > gap['start_monotonic']]
    gap['observer_work_available'] = 'observer_work' in startup
    gap['overlapping_observer_work'] = [dict(interval, operation=name)
        for name, value in startup.get('observer_work', {}).items()
        for interval in value.get('slowest_intervals', [])
        if gap['status'] == 'analyzed' and interval['start_monotonic'] < gap['end_monotonic']
        and interval['end_monotonic'] > gap['start_monotonic']]
    graph = json.loads((directory / 'receiver1.json').read_text(encoding='utf-8'))
    bridge = json.loads((directory / 'bridge.json').read_text(encoding='utf-8'))
    topics = dict(graph.get('topics', []))
    return {'status': 'audit_complete', 'audit_version': 3, 'scoring_ready': False,
            'audit_script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'analysis_helper_sha256': {name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                      for name in ('process_memory.py', 'process_exit_observer.py')},
            'run_directory': str(directory.resolve()),
            'imu_gap': gap, 'memory': memory_evidence(startup.get('resources', []),
                bridge.get('camera_isolation', {}).get('close_started_monotonic')), 'discovered_candidates': {
                name: topics.get(name) for name in ('/sensing/gnss/pose', '/vehicle/status/velocity_status',
                                                    '/awsim/ground_truth/localization/kinematic_state')},
            'process_memory': summarize_process_memory(startup.get('resources', [])),
            'scope': 'Offline timing, memory and graph evidence; not causal diagnosis or runtime/scoring qualification',
            'input_sha256': {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                             for name in ('bridge-timestamps.jsonl', 'observer-timestamps.jsonl',
                                          'startup.json', 'receiver1.json', 'bridge.json')}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-directory', required=True, type=Path)
    args = parser.parse_args()
    report = audit(args.run_directory)
    output = args.run_directory / 'phase1-audit.json'
    output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2), flush=True)
    print('Audit evidence: ' + str(output), flush=True)


if __name__ == '__main__':
    main()
