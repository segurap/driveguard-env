"""Goal boundary, missing evidence, movement, generation and frame-offset regressions."""
import math
import unittest

from test_truth_contract import frame
from truth_goal import GoalContract, GoalTracker, rotate


def sample(time, **changes):
    values = dict(sequence=int(time*10), stamp_sec=int(time), stamp_nanosec=round((time-int(time))*1e9),
                  base_link_offset_body_m=dict(x=0, y=0, z=0), base_link_mapping_qualified=True)
    values.update(changes)
    return frame(**values)


class GoalTests(unittest.TestCase):
    def tracker(self):
        return GoalTracker(GoalContract(0, 0, 0, 0))

    def dwell(self, tracker, start=0):
        values = [tracker.observe(sample(start+i/2)) for i in range(5)]
        self.assertEqual(values, [False, False, False, False, True])

    def test_continuous_stop_dwell(self):
        self.dwell(self.tracker())

    def test_leave_and_reenter_requires_new_full_dwell(self):
        tracker = self.tracker()
        self.dwell(tracker)
        self.assertFalse(tracker.observe(sample(2.5, position_m=dict(x=0.501, y=0, z=0))))
        self.dwell(tracker, 3)

    def test_gap_cannot_fill_dwell(self):
        tracker = self.tracker()
        tracker.observe(sample(0))
        self.assertFalse(tracker.observe(sample(3)))

    def test_one_reordered_frame_is_discarded_and_resets_dwell(self):
        tracker = self.tracker()
        tracker.observe(sample(0))
        tracker.observe(sample(0.5))
        self.assertFalse(tracker.observe(sample(0.25)))
        self.assertEqual(tracker.dropped_reordered, 1)
        self.dwell(tracker, 1)

    def test_repeated_reordering_is_still_fatal(self):
        tracker = self.tracker()
        tracker.observe(sample(1))
        for value in (0.1, 0.2, 0.3):
            self.assertFalse(tracker.observe(sample(value)))
        with self.assertRaisesRegex(ValueError, 'Repeated reordered'):
            tracker.observe(sample(0.4))

    def test_session_change_cannot_fill_dwell(self):
        tracker = self.tracker()
        tracker.observe(sample(0))
        tracker.observe(sample(0.5))
        self.assertFalse(tracker.observe(sample(3, session_id='new')))

    def test_wrong_heading_height_and_motion_do_not_count(self):
        for changes in (dict(position_m=dict(x=0, y=0, z=0.3)),
                        dict(orientation=dict(x=0, y=0, z=1, w=0)),
                        dict(linear_velocity_body_mps=dict(x=0, y=0.2, z=0))):
            tracker = self.tracker()
            for i in range(7):
                self.assertFalse(tracker.observe(sample(i/2, **changes)))

    def test_unqualified_mapping_is_unknown(self):
        self.assertIsNone(self.tracker().observe(sample(0, base_link_mapping_qualified=False)))

    def test_roll_rotates_height_offset_instead_of_adding_map_z(self):
        q = dict(x=math.sqrt(0.5), y=0, z=0, w=math.sqrt(0.5))
        actual = rotate(q, [0, 0, 0.04])
        for a, b in zip(actual, [0, -0.04, 0]):
            self.assertAlmostEqual(a, b)

    def test_nonfinite_or_negative_contract_rejected(self):
        for change in (dict(x=float('nan')), dict(dwell_seconds=-1), dict(max_gap_seconds=0)):
            values = dict(x=0, y=0, z=0, yaw=0)
            values.update(change)
            with self.assertRaises(ValueError):
                GoalContract(**values)

    def test_radius_boundary_is_inclusive(self):
        tracker = self.tracker()
        for i in range(5):
            result = tracker.observe(sample(i/2, position_m=dict(x=0.5, y=0, z=0)))
        self.assertTrue(result)

    def test_marker_velocity_during_turn_prevents_false_stop(self):
        tracker = self.tracker()
        for i in range(7):
            self.assertFalse(tracker.observe(sample(i/2, base_link_offset_body_m=dict(x=0, y=0, z=0.04),
                angular_velocity_body_radps=dict(x=10, y=0, z=0))))


if __name__ == '__main__':
    unittest.main()
