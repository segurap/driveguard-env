"""Readiness cannot be inferred from API enum numbers, invalid pose or missing truth."""
import copy
import json
import unittest

from review_localization_readiness import review
from test_truth_contract import frame


def evidence():
    truth = frame(base_link_mapping_qualified=True, qualification_case='normal',
                  base_link_offset_body_m=dict(x=0, y=0, z=0.04))
    return {'topics': {
        '/api/localization/initialization_state': {'last_sample': {'state': 7}},
        '/localization/kinematic_state': {'last_sample': {
            'header': {'frame_id': 'map', 'stamp': {'sec': 1, 'nanosec': 0}}, 'child_frame_id': 'base_link',
            'pose': {'pose': {'position': dict(x=0, y=0, z=0.04), 'orientation': dict(x=0, y=0, z=0, w=1)}}}},
        '/tf': {'last_sample': {'transforms': [{'header': {'frame_id': 'map'}, 'child_frame_id': 'base_link'}]}},
        '/driveguard/ground_truth': {'last_sample': {'data': json.dumps(truth)}}},
        'state_constants': {'/api/localization/initialization_state': {'INITIALIZED': 7, 'INITIALIZING': 2}}}


class ReadinessTests(unittest.TestCase):
    def test_matching_initialized_pose_tf_and_truth_are_required(self):
        self.assertTrue(review(evidence())['localization_ready'])

    def test_initializing_is_not_ready(self):
        data = evidence()
        data['topics']['/api/localization/initialization_state']['last_sample']['state'] = 2
        self.assertFalse(review(data)['localization_ready'])

    def test_missing_truth_or_tf_cannot_pass(self):
        for topic in ('/driveguard/ground_truth', '/tf'):
            data = evidence()
            del data['topics'][topic]
            self.assertFalse(review(data)['localization_ready'])

    def test_invalid_or_disagreeing_pose_is_not_ready(self):
        for key, value in (('z', float('nan')), ('x', 10)):
            data = evidence()
            data['topics']['/localization/kinematic_state']['last_sample']['pose']['pose']['position'][key] = value
            self.assertFalse(review(data)['localization_ready'])

    def test_enum_numbers_are_not_guessed(self):
        data = copy.deepcopy(evidence())
        data['state_constants'] = {}
        self.assertFalse(review(data)['localization_ready'])


if __name__ == '__main__':
    unittest.main()
