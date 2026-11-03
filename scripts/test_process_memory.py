"""Memory ownership must not confuse reused PIDs, missing data or shared RSS."""

import unittest
from unittest.mock import Mock, MagicMock

from process_memory import collect_process_memory, parse_status, summarize_process_memory


def stat(start):
    fields = ['S'] + ['0'] * 19
    fields[19] = str(start)
    return '42 (component worker) ' + ' '.join(fields)


class ProcessMemoryTests(unittest.TestCase):
    def test_status_fields_keep_missing_values_unknown(self):
        result = parse_status('VmRSS: 200 kB\nVmSwap: 50 kB\nRssAnon: 120 kB\nThreads: 4')
        self.assertEqual(result['VmRSS_kib'], 200)
        self.assertEqual(result['VmSwap_kib'], 50)
        self.assertIsNone(result['RssFile_kib'])

    def test_wrong_units_and_negative_values_are_not_memory_evidence(self):
        result = parse_status('VmRSS: 200 MB\nVmSwap: -1 kB')
        self.assertIsNone(result['VmRSS_kib'])
        self.assertIsNone(result['VmSwap_kib'])

    def test_identity_change_during_read_discards_the_snapshot(self):
        root, directory = MagicMock(), MagicMock()
        root.__truediv__.return_value = directory
        handles = {name: Mock() for name in ('stat', 'status', 'cmdline')}
        directory.__truediv__.side_effect = handles.__getitem__
        handles['stat'].read_text.side_effect = [stat(123), stat(456)]
        handles['status'].read_text.return_value = 'VmRSS: 200 kB'
        handles['cmdline'].read_bytes.return_value = b'/path/component\0--ros-args'
        result = collect_process_memory({42: '123'}, proc_root=root)
        self.assertEqual(result['processes'], [])
        self.assertIn('pid_reused_during_read', result['unavailable'][0]['error'])

    def test_summary_does_not_merge_reused_pid_or_sum_shared_rss(self):
        rows = [{'pid': 42, 'start_ticks': start, 'role': 'autoware_descendant', 'command': 'component',
                 'VmRSS_kib': rss, 'VmSwap_kib': swap} for start, rss, swap in (('123', 200, 50), ('456', 300, None))]
        result = summarize_process_memory([{'process_memory': {'processes': rows}}])
        self.assertEqual(result['process_identities'], 2)
        self.assertEqual(result['largest_rss'][0]['peak_rss_kib'], 300)
        self.assertEqual(len(result['largest_swap']), 1)
        self.assertNotIn('total_rss', result)

    def test_old_runs_have_no_process_records_not_zero_memory(self):
        result = summarize_process_memory([{'memory': 'MemAvailable: 1 kB'}])
        self.assertEqual(result['status'], 'not_recorded')
        self.assertEqual(result['largest_rss'], [])


if __name__ == '__main__':
    unittest.main()
