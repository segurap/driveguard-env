"""Check observer gaps are not confused with simulator outages."""

import unittest

from audit_phase1_evidence import IMU, gap_evidence, memory_evidence


class GapEvidenceTests(unittest.TestCase):
    def test_memory_pressure_summary_keeps_shutdown_coverage_gap_explicit(self):
        def row(start, available, swap_free):
            return {'collection_started_monotonic': start, 'collection_finished_monotonic': start + 1,
                    'memory': f'MemTotal: 8192 kB\nMemAvailable: {available} kB\n'
                              f'SwapTotal: 4096 kB\nSwapFree: {swap_free} kB\n'}
        result = memory_evidence([row(1, 1024, 3072), row(3, 512, 1024)], close_started=10)
        self.assertEqual(result['minimum_available_kib'], 512)
        self.assertEqual(result['peak_swap_used_kib'], 3072)
        self.assertEqual(result['gap_from_last_collection_end_to_close_seconds'], 6)
        self.assertFalse(result['collection_overlaps_close_start'])

    def test_unavailable_memory_is_not_reported_as_zero_usage(self):
        result = memory_evidence([{'memory': 'MemAvailable: 50 kB'}])
        self.assertEqual(result['status'], 'unavailable')
        self.assertIsNone(result['minimum_available_kib'])
        self.assertIsNone(result['peak_swap_used_kib'])

    def test_inconsistent_swap_counters_are_not_used(self):
        result = memory_evidence([{'memory': 'MemTotal: 100 kB\nMemAvailable: 50 kB\n'
                                  'SwapTotal: 100 kB\nSwapFree: 101 kB'}])
        self.assertEqual(result['valid_samples'], 0)
        self.assertEqual(result['skipped_samples'], 1)

    def test_source_continues_during_observer_gap(self):
        observer = [{'topic': IMU, 'received_monotonic': value} for value in (1, 2, 10)]
        source = [{'topic': IMU, 'received_monotonic': value} for value in (2, 3, 4, 10)]
        result = gap_evidence(source, observer)
        self.assertEqual(result['gap_seconds'], 8)
        self.assertEqual(result['source_samples_inside_gap'][IMU], 2)
        self.assertEqual(result['interpretation'], 'Source reception continued')

    def test_missing_observer_samples_are_not_zero_gap(self):
        self.assertEqual(gap_evidence([], [])['status'], 'insufficient_samples')


if __name__ == '__main__':
    unittest.main()
