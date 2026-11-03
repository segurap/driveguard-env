"""Route requests require valid localization, stopped mode, unset route and bounded geometry."""
import json
import unittest

from check_baseline_route import preconditions, validate_candidate
from test_localization_readiness import evidence


def inputs():
    data = evidence()
    data['state_constants'].update({'/api/operation_mode/state': {'STOP': 5}, '/api/routing/state': {'UNSET': 8}})
    data['topics'].update({'/api/operation_mode/state': {'last_sample': {'mode': 5}},
                           '/api/routing/state': {'last_sample': {'state': 8}}})
    pose = dict(x=0,y=0,z=0,yaw=0)
    return data, {'candidate': {'start': dict(pose), 'goal': dict(pose,x=10), 'forward_distance_m': 10}}


class RouteGuardTests(unittest.TestCase):
    def test_ready_stopped_unset_candidate_can_proceed(self):
        data, candidate = inputs()
        validate_candidate(candidate)
        self.assertEqual(preconditions(data, candidate), [])

    def test_existing_route_or_nonstop_mode_blocks_request(self):
        for name, field in (('/api/routing/state','state'),('/api/operation_mode/state','mode')):
            data,candidate=inputs()
            data['topics'][name]['last_sample'][field]=99
            self.assertTrue(preconditions(data,candidate))

    def test_moving_ego_cannot_set_candidate_route(self):
        data,candidate=inputs()
        value=data['topics']['/driveguard/ground_truth']['last_sample']
        truth = json.loads(value['data'])
        truth['linear_velocity_body_mps']['x'] = 0.5
        value['data'] = json.dumps(truth)
        self.assertIn('Ego is moving',preconditions(data,candidate))

    def test_invalid_or_unbounded_goal_is_rejected(self):
        for invalid in (float('nan'),float('inf')):
            _, candidate = inputs()
            candidate['candidate']['goal']['x'] = invalid
            with self.assertRaises(ValueError):
                validate_candidate(candidate)
        _, candidate = inputs()
        candidate['candidate']['forward_distance_m'] = 100
        with self.assertRaises(ValueError):
            validate_candidate(candidate)


if __name__ == '__main__':
    unittest.main()
