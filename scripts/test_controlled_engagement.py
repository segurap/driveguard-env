import json
import unittest

from controlled_engagement import (
    abort_reasons,
    expected_route_arrival_transition,
    goal_tracker_from_candidate,
    parse_memory_available_kib,
    truth_state,
    unseen_sample,
    validate_velocity_limit,
)


def topics(now=10.0, speed=0.5, x=1.0):
    truth = {'linear_velocity_body_mps': {'x': speed, 'y': 0.0, 'z': 0.0},
             'position_m': {'x': x, 'y': 2.0, 'z': 3.0}}
    data = {name: {'last_monotonic': now} for name in
            ('/clock', '/localization/kinematic_state', '/planning/trajectory')}
    data['/driveguard/ground_truth'] = {'last_monotonic': now, 'last_sample': {'data': json.dumps(truth)}}
    return data


class ControlledEngagementTests(unittest.TestCase):
    def test_truth_state(self):
        speed, position = truth_state(topics())
        self.assertEqual(speed, 0.5)
        self.assertEqual(position, (1.0, 2.0, 3.0))

    def test_accepts_fresh_bounded_motion(self):
        self.assertEqual(abort_reasons(topics(), 10.1, (0.0, 2.0, 3.0), 2.0, 2.0), [])

    def test_rejects_stale_fast_or_distant_state(self):
        reasons = abort_reasons(topics(now=8.0, speed=3.0, x=4.0), 10.0, (0.0, 2.0, 3.0), 2.0, 2.0)
        self.assertTrue(any('stale' in reason for reason in reasons))
        self.assertTrue(any('speed' in reason for reason in reasons))
        self.assertTrue(any('displacement' in reason for reason in reasons))

    def test_parses_mem_available_and_rejects_low_headroom(self):
        available = parse_memory_available_kib('MemTotal: 8000000 kB\nMemAvailable: 400000 kB\n')
        self.assertEqual(available, 400000)
        reasons = abort_reasons(topics(), 10.1, (0.0, 2.0, 3.0), 2.0, 2.0, available)
        self.assertTrue(any('MemAvailable' in reason for reason in reasons))

    def test_builds_frozen_goal_tracker(self):
        candidate = {'candidate': {'goal': {'x': 1.0, 'y': 2.0, 'z': 3.0, 'yaw': 0.4}}}
        tracker = goal_tracker_from_candidate(candidate)
        self.assertEqual(tracker.contract.x, 1.0)
        self.assertEqual(tracker.contract.yaw, 0.4)

    def test_cached_truth_callback_is_evaluated_only_once(self):
        values = topics()
        sample, token = unseen_sample(values, '/driveguard/ground_truth', None)
        self.assertIsNotNone(sample)
        repeated, same_token = unseen_sample(values, '/driveguard/ground_truth', token)
        self.assertIsNone(repeated)
        self.assertEqual(same_token, token)

    def test_velocity_limit_must_stay_below_abort_guard(self):
        self.assertEqual(validate_velocity_limit(2.0, 3.0), 2.0)
        for cap in (0.0, -1.0, 3.0, 3.1):
            with self.subTest(cap=cap), self.assertRaises(ValueError):
                validate_velocity_limit(cap, 3.0)

    def test_only_route_arrival_stop_is_an_expected_mode_exit(self):
        self.assertTrue(expected_route_arrival_transition(True, False, True))
        for values in ((False, False, True), (True, False, False), (True, True, False)):
            with self.subTest(values=values):
                self.assertFalse(expected_route_arrival_transition(*values))


if __name__ == '__main__':
    unittest.main()
