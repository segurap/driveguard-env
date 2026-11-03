"""ROS/PowerShell-free checks for diagnostic window selection."""

from datetime import datetime, timezone
import unittest

from collect_platform_diagnostics import ROOT, run_window


class PlatformWindowTests(unittest.TestCase):
    directory = ROOT / 'artifacts/phase1/autoware-bridge-20261101T131546905053Z'

    def test_run_window_has_one_minute_margins(self):
        start, end = run_window(self.directory, {'finished_utc': '2026-11-01T13:20:26.204236+00:00'})
        self.assertEqual(start, datetime(2026, 11, 1, 13, 14, 46, 905053, tzinfo=timezone.utc))
        self.assertEqual(end, datetime(2026, 11, 1, 13, 21, 26, 204236, tzinfo=timezone.utc))

    def test_offset_end_is_normalized_to_utc(self):
        _, end = run_window(self.directory, {'finished_utc': '2026-11-01T08:20:26-05:00'})
        self.assertEqual(end.hour, 13)
        self.assertEqual(end.minute, 21)

    def test_naive_end_is_rejected(self):
        with self.assertRaises(ValueError):
            run_window(self.directory, {'finished_utc': '2026-11-01T13:20:26'})

    def test_reverse_window_is_rejected(self):
        with self.assertRaises(ValueError):
            run_window(self.directory, {'finished_utc': '2026-11-01T13:10:00Z'})

    def test_unbounded_window_is_rejected(self):
        with self.assertRaises(ValueError):
            run_window(self.directory, {'finished_utc': '2026-11-02T13:20:26Z'})

    def test_external_directory_is_rejected(self):
        with self.assertRaises(ValueError):
            run_window(ROOT.parent / self.directory.name, {'finished_utc': '2026-11-01T13:20:26Z'})


if __name__ == '__main__':
    unittest.main()
