"""Bounded callback traces and ROS-independent analysis for P1-04.

Only clock and raw IMU are traced. Cross-process intervals require matching Linux
boot IDs. A callback interval excludes Windows publication and TCP ingress delay.
"""

from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import median

TOPICS = ('/clock', '/sensing/imu/tamagawa/imu_raw')


class TraceWriter:
    def __init__(self, path, stage, limit=200000):
        self.handle = None
        self.count = 0
        self.dropped = 0
        self.error = None
        self.limit = limit
        self.clock = None
        self.clock_received = None
        try:
            boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
            self.handle = Path(path).open('x', encoding='utf-8', buffering=65536)
            self._write({'kind': 'metadata', 'version': 1, 'stage': stage, 'boot_id': boot,
                         'session': Path(path).parent.name, 'row_limit': limit, 'topics': TOPICS})
        except OSError as error:
            self.error = str(error)

    def _write(self, row):
        if self.handle and not self.error:
            try:
                self.handle.write(json.dumps(row, separators=(',', ':')) + '\n')
            except OSError as error:
                self.error = str(error)

    def record(self, topic, stamp, frame, payload, received, publish_started=None, publish_returned=None):
        if topic == '/clock':
            self.clock, self.clock_received = stamp, received
        if self.count >= self.limit:
            self.dropped += 1
            return
        self.count += 1
        self._write({'kind': 'sample', 'topic': topic, 'stamp_ns': stamp, 'frame_id': frame,
                     'sha256': hashlib.sha256(payload).hexdigest(), 'received_monotonic': received,
                     'publish_started_monotonic': publish_started, 'publish_returned_monotonic': publish_returned,
                     'clock_context_stamp_ns': self.clock, 'clock_context_received_monotonic': self.clock_received})

    def flush(self):
        if self.handle:
            try:
                self.handle.flush()
            except OSError as error:
                self.error = str(error)

    def status(self):
        return {'rows_attempted': self.count, 'rows_dropped_at_limit': self.dropped, 'error': self.error}

    def close(self):
        self._write(dict(self.status(), kind='summary'))
        self.flush()
        if self.handle:
            try:
                self.handle.close()
            except OSError as error:
                self.error = str(error)
            finally:
                self.handle = None


def read_trace(path):
    metadata, summary, rows = {}, {}, []
    malformed = 0
    with Path(path).open(encoding='utf-8') as stream:
        for line in stream:
            try:
                row = json.loads(line)
                if row['kind'] == 'metadata':
                    metadata = row
                elif row['kind'] == 'summary':
                    summary = row
                elif row['kind'] == 'sample':
                    if row['topic'] not in TOPICS:
                        raise ValueError('Unexpected traced topic')
                    for field in ('stamp_ns', 'frame_id', 'sha256', 'received_monotonic'):
                        if field not in row:
                            raise ValueError('Incomplete sample')
                    rows.append(row)
            except (ValueError, KeyError, TypeError):
                malformed += 1
    return metadata, summary, rows, malformed


def stats(values):
    return {'count': len(values), 'min': min(values), 'median': median(values), 'max': max(values)} if values else None


def analyze_session(directory, observer_filename='observer-timestamps.jsonl', observer_stage='observer_local',
                    output_filename='timestamp-analysis.json'):
    directory = Path(directory)
    source_meta, source_summary, source, source_bad = read_trace(directory / 'bridge-timestamps.jsonl')
    local_meta, local_summary, local, local_bad = read_trace(directory / observer_filename)
    comparable = bool(source_meta.get('boot_id') and source_meta.get('boot_id') == local_meta.get('boot_id')
                      and source_meta.get('stage') == 'bridge_tcp_to_local'
                      and local_meta.get('stage') == observer_stage
                      and source_meta.get('session') and source_meta.get('session') == local_meta.get('session')
                      and source_meta.get('version') == local_meta.get('version') == 1)
    result = {'status': 'analyzed' if comparable else 'incomparable_clock_or_stage',
              'health_verdict': 'not_assessed',
              'scope': 'Unique exact stamp/frame/serialized-payload matches; Linux callback intervals only, not Windows-to-ROS latency or loss rate',
              'source_metadata': source_meta, 'observer_metadata': local_meta,
              'source_summary': source_summary, 'observer_summary': local_summary,
              'malformed_rows': source_bad + local_bad, 'topics': {}}
    if comparable and (source_bad or local_bad or not source_summary or not local_summary
                       or source_summary.get('error') or local_summary.get('error')
                       or source_summary.get('rows_dropped_at_limit') or local_summary.get('rows_dropped_at_limit')):
        result['status'] = 'partial'
    for topic in TOPICS:
        indexes = []
        for rows in (source, local):
            index = defaultdict(list)
            for row in rows:
                if row['topic'] == topic:
                    index[(row['stamp_ns'], row['frame_id'], row['sha256'])].append(row)
            indexes.append(index)
        left, right = indexes
        common = left.keys() & right.keys()
        unique = [key for key in common if len(left[key]) == len(right[key]) == 1]
        callback_delays, publish_calls, source_ages, local_ages = [], [], [], []
        negative = 0
        for key in unique:
            before, after = left[key][0], right[key][0]
            if comparable:
                delay = after['received_monotonic'] - before['received_monotonic']
                if delay < 0:
                    negative += 1
                else:
                    callback_delays.append(delay)
            started, ended = before.get('publish_started_monotonic'), before.get('publish_returned_monotonic')
            if started is not None and ended is not None:
                publish_calls.append(ended - started)
            for row, ages in ((before, source_ages), (after, local_ages)):
                if row.get('clock_context_stamp_ns') is not None:
                    ages.append((row['clock_context_stamp_ns'] - row['stamp_ns']) / 1e9)
        result['topics'][topic] = {
            'source_rows': sum(map(len, left.values())), 'observer_rows': sum(map(len, right.values())),
            'uniquely_matched_samples': len(unique),
            'ambiguous_common_keys_excluded': len(common) - len(unique),
            'source_rows_not_uniquely_matched': sum(map(len, left.values())) - len(unique),
            'observer_rows_not_uniquely_matched': sum(map(len, right.values())) - len(unique),
            'negative_callback_intervals_excluded': negative,
            'tcp_callback_to_local_callback_seconds': stats(callback_delays),
            'source_publish_call_seconds': stats(publish_calls),
            'source_signed_age_vs_received_clock_seconds': stats(source_ages),
            'observer_signed_age_vs_received_clock_seconds': stats(local_ages),
        }
    (directory / output_filename).write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result
