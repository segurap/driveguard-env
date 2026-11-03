import unittest

from driveguard_core.evaluator import Outcome, RunEvidence, VehicleObservation, evaluate_run
from driveguard_core.scenario import scenario_from_mapping


def make_scenario(max_time_to_stop_s: float = 4.0, max_distance_after_fault_m: float = 5.0):
    return scenario_from_mapping(
        {
            "scenario_id": "fault_eval_test",
            "autoware_configuration": "reference",
            "initial_pose": {"x": 0, "y": 0, "z": 0, "yaw": 0},
            "destination": {"x": 20, "y": 0, "z": 0, "yaw": 0},
            "timeout_s": 30,
            "evaluation": {
                "stop_speed_threshold_mps": 0.1,
                "stopped_duration_s": 1.0,
                "max_observation_gap_s": 0.6,
                "max_time_to_stop_s": max_time_to_stop_s,
                "max_distance_after_fault_m": max_distance_after_fault_m,
                "require_route_completion": True,
            },
            "fault": {
                "type": "gnss_loss",
                "target_interface": "/sensing/gnss/pose",
                "activation_time_s": 10.0,
                "duration_s": 2.0,
            },
        }
    )


def stopping_observations():
    return [
        VehicleObservation(9.5, -0.5, 0.0, 1.0),
        VehicleObservation(10.0, 0.0, 0.0, 1.0),
        VehicleObservation(10.5, 0.5, 0.0, 0.5),
        VehicleObservation(11.0, 0.75, 0.0, 0.05),
        VehicleObservation(11.5, 0.75, 0.0, 0.04),
        VehicleObservation(12.0, 0.75, 0.0, 0.03),
    ]


class EvaluatorTests(unittest.TestCase):
    def test_passes_from_simulator_metrics(self) -> None:
        result = evaluate_run(
            make_scenario(),
            RunEvidence(stopping_observations(), True, False, actual_fault_activation_s=10.0),
        )

        self.assertEqual(result.outcome, Outcome.PASSED)
        self.assertEqual(result.metrics.time_to_stop_s, 2.0)
        self.assertAlmostEqual(result.metrics.distance_after_fault_m, 0.75)

    def test_fails_when_stop_time_exceeds_limit(self) -> None:
        result = evaluate_run(
            make_scenario(max_time_to_stop_s=1.5),
            RunEvidence(stopping_observations(), True, False, actual_fault_activation_s=10.0),
        )

        self.assertEqual(result.outcome, Outcome.FAILED)
        self.assertIn("time to stop", result.explanation)

    def test_fails_when_post_fault_distance_exceeds_limit(self) -> None:
        result = evaluate_run(
            make_scenario(max_distance_after_fault_m=0.5),
            RunEvidence(stopping_observations(), True, False, actual_fault_activation_s=10.0),
        )

        self.assertEqual(result.outcome, Outcome.FAILED)
        self.assertIn("distance after fault", result.explanation)

    def test_fails_on_collision(self) -> None:
        result = evaluate_run(
            make_scenario(),
            RunEvidence(stopping_observations(), True, True, actual_fault_activation_s=10.0),
        )

        self.assertEqual(result.outcome, Outcome.FAILED)
        self.assertIn("collision", result.explanation)

    def test_fails_when_required_route_is_not_completed(self) -> None:
        result = evaluate_run(
            make_scenario(),
            RunEvidence(stopping_observations(), False, False, actual_fault_activation_s=10.0),
        )

        self.assertEqual(result.outcome, Outcome.FAILED)
        self.assertIn("route was not completed", result.explanation)

    def test_marks_missing_fault_activation_invalid(self) -> None:
        result = evaluate_run(make_scenario(), RunEvidence(stopping_observations(), True, False))

        self.assertEqual(result.outcome, Outcome.INVALID)
        self.assertIn("actual fault activation time is unavailable", result.explanation)

    def test_marks_incomplete_stop_window_invalid(self) -> None:
        result = evaluate_run(
            make_scenario(),
            RunEvidence(stopping_observations()[:3], True, False, actual_fault_activation_s=10.0),
        )

        self.assertEqual(result.outcome, Outcome.INVALID)
        self.assertIn("stop-evaluation window", result.explanation)

    def test_no_stop_after_full_window_fails(self) -> None:
        observations = [
            VehicleObservation(10.0 + step * 0.5, step * 0.5, 0.0, 1.0)
            for step in range(9)
        ]
        result = evaluate_run(
            make_scenario(),
            RunEvidence(observations, True, False, actual_fault_activation_s=10.0),
        )

        self.assertEqual(result.outcome, Outcome.FAILED)
        self.assertIsNone(result.metrics.time_to_stop_s)

    def test_sparse_samples_do_not_establish_continuous_stop(self) -> None:
        observations = [
            VehicleObservation(10.0, 0.0, 0.0, 0.05),
            VehicleObservation(11.0, 0.0, 0.0, 0.05),
            VehicleObservation(12.0, 0.0, 0.0, 0.05),
            VehicleObservation(14.0, 0.0, 0.0, 0.05),
        ]
        result = evaluate_run(
            make_scenario(),
            RunEvidence(observations, True, False, actual_fault_activation_s=10.0),
        )

        self.assertEqual(result.outcome, Outcome.FAILED)
        self.assertIsNone(result.metrics.time_to_stop_s)

    def test_operator_abort_remains_aborted_and_records_intervention(self) -> None:
        evidence = RunEvidence(
            stopping_observations(), True, False, actual_fault_activation_s=10.0,
            operator_aborted=True, stop_request_time_s=11.0, stop_request_delivered=True,
        )
        result = evaluate_run(make_scenario(), evidence)

        self.assertEqual(result.outcome, Outcome.ABORTED)
        self.assertEqual(result.metrics.stop_request_time_s, 11.0)
        self.assertTrue(result.metrics.stop_request_delivered)

    def test_rejects_missing_collision_evidence(self) -> None:
        result = evaluate_run(
            make_scenario(),
            RunEvidence(stopping_observations(), True, None, actual_fault_activation_s=10.0),
        )

        self.assertEqual(result.outcome, Outcome.INVALID)
        self.assertIn("collision evidence is unavailable", result.explanation)


if __name__ == "__main__":
    unittest.main()
