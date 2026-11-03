"""Regression checks for retained clock-trace review."""
import json
from pathlib import Path
import tempfile
import unittest

from review_clock_trace import review


class ClockTraceReviewTests(unittest.TestCase):
    def test_detects_zero_regression_and_gap(self):
        with tempfile.TemporaryDirectory(dir='artifacts') as directory:
            path = Path(directory) / 'trace.jsonl'
            rows = [
                {'kind': 'sample', 'topic': '/clock', 'stamp_ns': 0, 'received_monotonic': 1.0},
                {'kind': 'sample', 'topic': '/clock', 'stamp_ns': 10, 'received_monotonic': 1.1},
                {'kind': 'sample', 'topic': '/clock', 'stamp_ns': 5, 'received_monotonic': 2.1},
                {'kind': 'sample', 'topic': '/other', 'stamp_ns': 0, 'received_monotonic': 9.0},
            ]
            path.write_text('\n'.join(json.dumps(row) for row in rows))
            result = review(path)
        self.assertEqual(result['sample_count'], 3)
        self.assertEqual(result['zero_stamp_count'], 1)
        self.assertEqual(result['regression_count'], 1)
        self.assertAlmostEqual(result['largest_receive_gaps'][0]['seconds'], 1.0)


if __name__ == '__main__':
    unittest.main()
