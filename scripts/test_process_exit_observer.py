"""Exit observation must distinguish OS state, PID reuse and unavailable evidence."""

from pathlib import Path
import tempfile
import unittest

from process_exit_observer import ProcessExitObserver, parse_stat


def stat(state='S', start=123):
    fields = [state] + ['0'] * 19
    fields[11], fields[12], fields[19] = '7', '4', str(start)
    return '42 (worker (camera)) ' + ' '.join(fields)


class ProcessExitObserverTests(unittest.TestCase):
    def test_stat_handles_parentheses_and_cpu_tick_fields(self):
        self.assertEqual(parse_stat(stat()),
                         {'state': 'S', 'user_ticks': 7, 'system_ticks': 4, 'start_ticks': '123'})

    def test_pid_reuse_is_terminal_and_not_attributed_to_original_worker(self):
        with tempfile.TemporaryDirectory() as directory:
            proc = Path(directory) / '42'
            proc.mkdir()
            (proc / 'stat').write_text(stat())
            observer = ProcessExitObserver(42, Path(directory))
            self.assertFalse(observer.sample())
            (proc / 'stat').write_text(stat(start=456))
            self.assertTrue(observer.sample())
            self.assertEqual(observer.snapshot()['samples'][-1]['state'], 'pid_reused')

    def test_missing_and_malformed_stat_are_distinct(self):
        with tempfile.TemporaryDirectory() as directory:
            observer = ProcessExitObserver(42, Path(directory))
            self.assertTrue(observer.sample())
            self.assertEqual(observer.snapshot()['samples'][-1]['state'], 'gone')
            proc = Path(directory) / '42'
            proc.mkdir()
            (proc / 'stat').write_text('incomplete')
            other = ProcessExitObserver(42, Path(directory))
            self.assertFalse(other.sample())
            self.assertEqual(other.snapshot()['samples'][-1]['state'], 'unavailable')

    def test_zombie_is_terminal_without_signalling(self):
        with tempfile.TemporaryDirectory() as directory:
            proc = Path(directory) / '42'
            proc.mkdir()
            (proc / 'stat').write_text(stat(state='Z'))
            observer = ProcessExitObserver(42, Path(directory))
            self.assertTrue(observer.sample())
            self.assertIsNotNone(observer.snapshot()['first_terminal_monotonic'])

    def test_close_records_fast_exit_between_periodic_samples(self):
        with tempfile.TemporaryDirectory() as directory:
            proc = Path(directory) / '42'
            proc.mkdir()
            (proc / 'stat').write_text(stat())
            observer = ProcessExitObserver(42, Path(directory), expected_start_ticks='123')
            observer.sample()
            (proc / 'stat').unlink()
            result = observer.close()
            self.assertEqual(result['samples'][-1]['state'], 'gone')
            self.assertIsNotNone(result['first_terminal_monotonic'])
            self.assertTrue(result['identity_anchored_at_process_start'])


if __name__ == '__main__':
    unittest.main()
