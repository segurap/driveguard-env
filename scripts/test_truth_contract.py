"""Protocol guards prevent invalid orientation, stale epochs and false collision truth."""
import unittest

from truth_contract import StreamOrder, collision_state, validate_frame


def frame(**changes):
    value = dict(schema_version=1, frame_id='map', session_id='run-a', epoch=0, sequence=0,
                 stamp_sec=1, stamp_nanosec=0, position_m=dict(x=0, y=0, z=0),
                 orientation=dict(x=0, y=0, z=0, w=1), linear_velocity_body_mps=dict(x=0, y=0, z=0),
                 angular_velocity_body_radps=dict(x=0, y=0, z=0), active_contact_count=0, contacts=[],
                 initial_contact_state_known=False, collision_truth_qualified=False)
    return dict(value, **changes)


class TruthContractTests(unittest.TestCase):
    def test_zero_quaternion_cannot_pass_as_pose(self):
        with self.assertRaisesRegex(ValueError, 'Nonunit'):
            validate_frame(frame(orientation=dict(x=0, y=0, z=0, w=0)))

    def test_nonfinite_position_rejected(self):
        with self.assertRaisesRegex(ValueError, 'nonfinite'):
            validate_frame(frame(position_m=dict(x=float('nan'), y=0, z=0)))

    def test_boolean_coordinate_is_not_a_numeric_measurement(self):
        with self.assertRaises(ValueError):
            validate_frame(frame(position_m=dict(x=True, y=0, z=0)))

    def test_empty_contacts_do_not_mean_no_collision_without_qualification(self):
        self.assertIsNone(collision_state(frame()))
        self.assertIsNone(collision_state(frame(initial_contact_state_known=True)))
        self.assertFalse(collision_state(frame(initial_contact_state_known=True, collision_truth_qualified=True)))

    def test_duplicate_sequence_and_backwards_time_rejected(self):
        order = StreamOrder()
        order.accept(frame())
        with self.assertRaises(ValueError):
            order.accept(frame())
        with self.assertRaises(ValueError):
            order.accept(frame(sequence=1, stamp_sec=0))

    def test_new_session_explicitly_starts_a_new_generation(self):
        order = StreamOrder()
        self.assertFalse(order.accept(frame()))
        self.assertTrue(order.accept(frame(session_id='run-b', stamp_sec=0)))

    def test_delayed_frame_cannot_restore_retired_session(self):
        order = StreamOrder()
        order.accept(frame())
        order.accept(frame(session_id='run-b', stamp_sec=0))
        with self.assertRaisesRegex(ValueError, 'retired session'):
            order.accept(frame(sequence=100, stamp_sec=100))
        self.assertFalse(order.accept(frame(session_id='run-b', sequence=1, stamp_sec=0)))

    def test_epoch_cannot_regress_even_to_an_unobserved_epoch(self):
        order = StreamOrder()
        order.accept(frame(epoch=3))
        with self.assertRaisesRegex(ValueError, 'epoch regression'):
            order.accept(frame(epoch=2, sequence=20))
        self.assertFalse(order.accept(frame(epoch=3, sequence=1)))

    def test_forward_epoch_can_reset_time_and_sequence(self):
        order = StreamOrder()
        order.accept(frame(sequence=10, stamp_sec=20))
        self.assertTrue(order.accept(frame(epoch=1, stamp_sec=0)))
        self.assertFalse(order.accept(frame(epoch=1, sequence=1, stamp_sec=0)))

    def test_session_identity_must_be_nonempty_text(self):
        for identity in ([], 5, True, '   '):
            with self.subTest(identity=identity), self.assertRaises(ValueError):
                validate_frame(frame(session_id=identity))

    def test_brief_collision_remains_latched_after_separation(self):
        self.assertTrue(collision_state(frame(initial_contact_state_known=True, collision_truth_qualified=True,
                                             collision_seen_in_epoch=True)))
        self.assertIsNone(collision_state(frame(collision_seen_in_epoch=True)))


if __name__ == '__main__':
    unittest.main()
