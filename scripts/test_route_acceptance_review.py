"""Offline regression checks for the P1-06 accepted-route reviewer."""
import copy
import json
from pathlib import Path
import unittest

from review_route_acceptance import review


RUN = Path('artifacts/phase1/autoware-bridge-20261102T221209316556Z/route-acceptance.json')


class RouteAcceptanceReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.capture = json.loads(RUN.read_text())

    def test_retained_capture_passes(self):
        result = review(self.capture)
        self.assertEqual(result['status'], 'passed')
        self.assertEqual(result['measurements']['preferred_lanelet_ids'], [255])

    def test_engagement_or_wrong_lanelet_fails(self):
        for mutate in ('engage', 'lanelet'):
            capture = copy.deepcopy(self.capture)
            if mutate == 'engage':
                capture['engage_requested'] = True
            else:
                capture['observed']['topics']['/api/routing/route']['last_sample']['data'][-1]['segments'][0]['preferred']['id'] = 99
            self.assertEqual(review(capture)['status'], 'failed')

    def test_wrong_orientation_fails(self):
        capture = copy.deepcopy(self.capture)
        orientation = capture['observed']['topics']['/api/routing/route']['last_sample']['data'][-1]['goal']['orientation']
        orientation.update(x=0.0, y=0.0, z=1.0, w=0.0)
        self.assertFalse(review(capture)['checks']['goal_orientation_within_0_01_rad'])


if __name__ == '__main__':
    unittest.main()
