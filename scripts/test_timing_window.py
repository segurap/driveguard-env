import unittest

from timing_window import assess_timing_window


class TimingWindowTests(unittest.TestCase):
    def sample(self, gap=0.2):
        return {"count": 100, "max_receive_gap_seconds": gap,
                "header_regressions": 0, "negative_header_stamp_count": 0}

    def test_passes_complete_stable_window(self):
        window = {"duration_seconds": 61, "expected_topics": ["imu", "twist"],
                  "samples": {"imu": self.sample(), "twist": self.sample(0.5)},
                  "clock_regressions": 0}
        self.assertEqual("passed", assess_timing_window(window)["status"])

    def test_fails_short_or_late_window(self):
        window = {"duration_seconds": 30, "expected_topics": ["imu"],
                  "samples": {"imu": self.sample(0.501)}, "clock_regressions": 0}
        verdict = assess_timing_window(window)
        self.assertEqual("failed", verdict["status"])
        self.assertEqual(2, len(verdict["reasons"]))

    def test_fails_integrity_error(self):
        value = self.sample()
        value["negative_header_stamp_count"] = 1
        window = {"duration_seconds": 61, "expected_topics": ["imu"],
                  "samples": {"imu": value}, "clock_regressions": 1}
        self.assertEqual(2, len(assess_timing_window(window)["reasons"]))


if __name__ == "__main__":
    unittest.main()
