import unittest

from liveness_watchdog import StreamWatchdog


class StreamWatchdogTests(unittest.TestCase):
    def test_does_not_fail_before_first_sample(self):
        watchdog = StreamWatchdog('/clock', 5)
        self.assertIsNone(watchdog.observe(0, 20))

    def test_resets_on_progress(self):
        watchdog = StreamWatchdog('/clock', 5)
        self.assertIsNone(watchdog.observe(1, 10))
        self.assertIsNone(watchdog.observe(1, 14.9))
        self.assertIsNone(watchdog.observe(2, 20))
        self.assertIsNone(watchdog.observe(2, 24.9))

    def test_reports_silence_after_activity(self):
        watchdog = StreamWatchdog('/clock', 5)
        watchdog.observe(3, 10)
        failure = watchdog.observe(3, 15.1)
        self.assertEqual(failure['stream'], '/clock')
        self.assertEqual(failure['count'], 3)
        self.assertGreater(failure['silence_seconds'], 5)


if __name__ == '__main__':
    unittest.main()
