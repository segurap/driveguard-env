import time
import unittest

from check_engagement_readiness import readiness_reasons


class EngagementReadinessTests(unittest.TestCase):
    def ready(self):
        now = time.monotonic()
        def topic(sample):
            return {'last_sample': sample, 'last_monotonic': now}
        topics = {
            '/clock': topic({}), '/driveguard/ground_truth': topic({'data': json_truth()}),
            '/localization/kinematic_state': topic({}), '/planning/trajectory': topic({'points': [{}]}),
            '/api/localization/initialization_state': topic({'state': 3}),
            '/api/routing/state': topic({'state': 2}),
            '/api/operation_mode/state': topic({'is_in_transition': False,
                                                 'is_autoware_control_enabled': True,
                                                 'is_autonomous_mode_available': True}),
        }
        constants = {'/api/localization/initialization_state': {'INITIALIZED': 3},
                     '/api/routing/state': {'SET': 2}}
        commands = {name: 1 for name in ('/control/command/control_cmd', '/control/command/gear_cmd',
                                         '/control/command/hazard_lights_cmd',
                                         '/control/command/turn_indicators_cmd')}
        return topics, constants, {'commands_enabled': True, 'matched_destination_readers': commands}, now

    def test_ready(self):
        self.assertEqual([], readiness_reasons(*self.ready()))

    def test_rejects_unavailable_mode_or_reader(self):
        topics, constants, bridge, now = self.ready()
        topics['/api/operation_mode/state']['last_sample']['is_autonomous_mode_available'] = False
        bridge['matched_destination_readers']['/control/command/control_cmd'] = 0
        self.assertEqual(2, len(readiness_reasons(topics, constants, bridge, now)))

    def test_rejects_motion(self):
        topics, constants, bridge, now = self.ready()
        topics['/driveguard/ground_truth']['last_sample']['data'] = json_truth(0.2)
        self.assertIn('ego speed exceeds 0.1 m/s', readiness_reasons(topics, constants, bridge, now))


def json_truth(speed=0.0):
    import json
    return json.dumps({'linear_velocity_body_mps': {'x': speed, 'y': 0, 'z': 0}})


if __name__ == '__main__':
    unittest.main()
