"""ROS-free checks for matched-sample timing analysis and trace integrity."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from timestamp_trace import TOPICS, TraceWriter, analyze_session, read_trace


class TimestampTraceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def row(self, received, fingerprint='imu-a'):
        return {'kind': 'sample', 'topic': TOPICS[1], 'stamp_ns': 1000000000,
                'frame_id': 'imu', 'sha256': fingerprint, 'received_monotonic': received,
                'publish_started_monotonic': received + 0.1, 'publish_returned_monotonic': received + 0.2,
                'clock_context_stamp_ns': 5000000000}

    def write(self, source, local, local_boot='boot-a'):
        for name, stage, boot, rows in (
                ('bridge-timestamps.jsonl', 'bridge_tcp_to_local', 'boot-a', source),
                ('observer-timestamps.jsonl', 'observer_local', local_boot, local)):
            records = [{'kind': 'metadata', 'version': 1, 'stage': stage, 'boot_id': boot, 'session': 'test-session'},
                       *rows, {'kind': 'summary', 'rows_dropped_at_limit': 0, 'error': None}]
            (self.directory / name).write_text(''.join(json.dumps(row) + '\n' for row in records), encoding='utf-8')

    def test_matching_and_age_are_distinct_from_callback_interval(self):
        self.write([self.row(10)], [self.row(12)])
        result = analyze_session(self.directory)['topics'][TOPICS[1]]
        self.assertEqual(result['uniquely_matched_samples'], 1)
        self.assertEqual(result['tcp_callback_to_local_callback_seconds']['median'], 2)
        self.assertEqual(result['source_signed_age_vs_received_clock_seconds']['median'], 4)
        self.assertAlmostEqual(result['source_publish_call_seconds']['median'], 0.1)

    def test_dedicated_observer_requires_explicit_matching_stage(self):
        self.write([self.row(10)], [self.row(12)])
        records = [json.loads(line) for line in (self.directory / 'observer-timestamps.jsonl').read_text().splitlines()]
        records[0]['stage'] = 'p104_dedicated'
        (self.directory / 'p104-timestamps.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in records))
        rejected = analyze_session(self.directory, observer_filename='p104-timestamps.jsonl')
        self.assertEqual(rejected['status'], 'incomparable_clock_or_stage')
        accepted = analyze_session(self.directory, observer_filename='p104-timestamps.jsonl',
                                   observer_stage='p104_dedicated', output_filename='p104-timing.json')
        self.assertEqual(accepted['status'], 'analyzed')
        self.assertEqual(accepted['topics'][TOPICS[1]]['tcp_callback_to_local_callback_seconds']['max'], 2)

    def test_duplicate_identity_is_excluded_instead_of_guessed(self):
        self.write([self.row(10), self.row(11)], [self.row(12)])
        result = analyze_session(self.directory)['topics'][TOPICS[1]]
        self.assertEqual(result['ambiguous_common_keys_excluded'], 1)
        self.assertEqual(result['uniquely_matched_samples'], 0)
        self.assertIsNone(result['tcp_callback_to_local_callback_seconds'])

    def test_equal_stamp_with_different_payload_is_not_a_match(self):
        self.write([self.row(10)], [self.row(12, 'imu-b')])
        result = analyze_session(self.directory)['topics'][TOPICS[1]]
        self.assertEqual(result['uniquely_matched_samples'], 0)

    def test_different_boots_do_not_produce_cross_process_intervals(self):
        self.write([self.row(10)], [self.row(12)], local_boot='boot-b')
        result = analyze_session(self.directory)
        self.assertEqual(result['status'], 'incomparable_clock_or_stage')
        self.assertIsNone(result['topics'][TOPICS[1]]['tcp_callback_to_local_callback_seconds'])

    def test_negative_callback_interval_is_flagged(self):
        self.write([self.row(12)], [self.row(10)])
        result = analyze_session(self.directory)['topics'][TOPICS[1]]
        self.assertEqual(result['negative_callback_intervals_excluded'], 1)
        self.assertIsNone(result['tcp_callback_to_local_callback_seconds'])

    def test_truncated_row_is_reported_as_partial_evidence(self):
        self.write([self.row(10)], [self.row(12)])
        with (self.directory / 'observer-timestamps.jsonl').open('a', encoding='utf-8') as stream:
            stream.write('{"kind":')
        result = analyze_session(self.directory)
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(result['malformed_rows'], 1)

    def test_writer_cap_and_close_then_flush(self):
        path = self.directory / 'trace.jsonl'
        with patch('timestamp_trace.Path.read_text', return_value='boot-a'):
            writer = TraceWriter(path, 'observer_local', limit=1)
        writer.record('/clock', 1, '', b'payload', 10)
        writer.record('/clock', 2, '', b'payload', 11)
        writer.close()
        writer.flush()
        _, summary, rows, malformed = read_trace(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(summary['rows_dropped_at_limit'], 1)
        self.assertEqual(malformed, 0)


if __name__ == '__main__':
    unittest.main()
