import unittest
from dataclasses import replace

from driveguard_core.evaluator import Outcome, RunEvidence, VehicleObservation, evaluate_run
from driveguard_core.scenario import scenario_from_mapping


def make_scenario(max_time_to_stop_s: float = 4.0, max_distance_after_fault_m: float = 5.0):
    return scenario_from_mapping(
        {
            "schema_version": 1,
            "seed": 0,
            "clock_domain": "simulation",
            "run_start": "autonomous_ready",
            "configuration_identity": "sha256:" + "a" * 64,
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

        self.assertEqual(result.outcome, Outcome.INVALID)
        self.assertIn("gap", result.explanation)
        self.assertIsNone(result.metrics.time_to_stop_s)

    def test_invalid_numbers_and_types_do_not_produce_metrics(self):
        for field in ("timestamp_s", "x_m", "y_m", "speed_mps"):
            for value in (float("nan"), float("inf"), float("-inf"), True, "1", None):
                with self.subTest(field=field, value=value):
                    observations = stopping_observations()
                    observations[2] = replace(observations[2], **{field: value})
                    result = evaluate_run(make_scenario(), RunEvidence(observations, True, False, 10))
                    self.assertEqual(result.outcome, Outcome.INVALID)
                    self.assertIsNone(result.metrics.time_to_stop_s)
                    self.assertIsNone(result.metrics.distance_after_fault_m)

    def test_duplicate_reversed_negative_and_after_timeout_timestamps_are_invalid(self):
        for stamp in (10, 9, -1, 31):
            with self.subTest(stamp=stamp):
                observations = stopping_observations()
                observations[2] = replace(observations[2], timestamp_s=stamp)
                result = evaluate_run(make_scenario(), RunEvidence(observations, True, False, 10))
                self.assertEqual(result.outcome, Outcome.INVALID)

    def test_missing_activation_coverage_cannot_pass(self):
        result = evaluate_run(make_scenario(), RunEvidence(stopping_observations()[3:], True, False, 10))
        self.assertEqual(result.outcome, Outcome.INVALID)
        self.assertIn("cover actual fault activation", result.explanation)

    def test_invalid_activation_cannot_create_metrics(self):
        for activation in (-1, 30, 31, float("nan"), float("inf"), True, "10"):
            with self.subTest(activation=activation):
                result = evaluate_run(make_scenario(), RunEvidence(stopping_observations(), True, False, activation))
                self.assertEqual(result.outcome, Outcome.INVALID)
                self.assertIsNone(result.metrics.distance_after_fault_m)

    def test_missing_or_malformed_flags_are_invalid(self):
        for field in ("route_completed", "collision_detected", "operator_aborted"):
            for value in (None, 0, 1, "false"):
                with self.subTest(field=field, value=value):
                    evidence = replace(RunEvidence(stopping_observations(), True, False, 10), **{field: value})
                    self.assertEqual(evaluate_run(make_scenario(), evidence).outcome, Outcome.INVALID)

    def test_stop_intervention_is_aborted_without_operator_flag(self):
        for delivered in (True, False, None):
            evidence = RunEvidence(stopping_observations(), True, False, 10,
                                   stop_request_time_s=11, stop_request_delivered=delivered)
            self.assertEqual(evaluate_run(make_scenario(), evidence).outcome, Outcome.ABORTED)

    def test_abort_precedes_missing_and_corrupt_evidence(self):
        evidence = RunEvidence([VehicleObservation(float("nan"), 0, 0, 0)], None, None,
                               float("nan"), operator_aborted=True)
        result = evaluate_run(make_scenario(), evidence)
        self.assertEqual(result.outcome, Outcome.ABORTED)
        self.assertIsNone(result.metrics.distance_after_fault_m)

    def test_exact_stop_and_distance_limits_pass(self):
        result = evaluate_run(make_scenario(2.0, 0.75), RunEvidence(stopping_observations(), True, False, 10))
        self.assertEqual(result.outcome, Outcome.PASSED)

    def test_exact_speed_threshold_counts_but_brief_stop_does_not(self):
        observations = [replace(o, speed_mps=0.1) if o.timestamp_s >= 11 else o for o in stopping_observations()]
        self.assertEqual(evaluate_run(make_scenario(), RunEvidence(observations, True, False, 10)).outcome,
                         Outcome.PASSED)
        observations[4] = replace(observations[4], speed_mps=0.100001)
        result = evaluate_run(make_scenario(), RunEvidence(observations, True, False, 10))
        self.assertEqual(result.outcome, Outcome.INVALID)

    def test_pre_activation_stop_dwell_is_not_credited(self):
        observations = [VehicleObservation(9.5 + i * 0.5, 0, 0, 0) for i in range(4)]
        result = evaluate_run(make_scenario(), RunEvidence(observations, True, False, 10))
        self.assertEqual(result.outcome, Outcome.PASSED)
        self.assertEqual(result.metrics.time_to_stop_s, 1)

    def test_activation_between_samples_interpolates_distance(self):
        result = evaluate_run(make_scenario(), RunEvidence(stopping_observations(), True, False, 10.25))
        self.assertEqual(result.outcome, Outcome.PASSED)
        self.assertAlmostEqual(result.metrics.distance_after_fault_m, 0.5)
        self.assertEqual(result.metrics.time_to_stop_s, 1.75)

    def test_baseline_needs_observations_but_not_fault_metrics(self):
        scenario = replace(make_scenario(), fault=None)
        evidence = RunEvidence(stopping_observations(), True, False)
        result = evaluate_run(scenario, evidence)
        self.assertEqual(result.outcome, Outcome.PASSED)
        self.assertIsNone(result.metrics.time_to_stop_s)
        for observations in ([], stopping_observations()[:1]):
            self.assertEqual(evaluate_run(scenario, replace(evidence, observations=observations)).outcome,
                             Outcome.INVALID)
        self.assertEqual(evaluate_run(scenario, replace(evidence, actual_fault_activation_s=10)).outcome,
                         Outcome.INVALID)

    def test_gap_before_later_valid_stop_still_invalidates_distance(self):
        observations = stopping_observations()
        observations.pop(2)
        result = evaluate_run(make_scenario(), RunEvidence(observations, True, False, 10))
        self.assertEqual(result.outcome, Outcome.INVALID)
        self.assertIsNone(result.metrics.distance_after_fault_m)

    def test_negative_speed_is_invalid(self):
        observations = stopping_observations()
        observations[2] = replace(observations[2], speed_mps=-0.01)
        self.assertEqual(evaluate_run(make_scenario(), RunEvidence(observations, True, False, 10)).outcome,
                         Outcome.INVALID)

    def test_gap_exactly_at_limit_is_accepted(self):
        scenario = make_scenario()
        scenario = replace(scenario, evaluation=replace(scenario.evaluation, max_observation_gap_s=0.5))
        self.assertEqual(evaluate_run(scenario, RunEvidence(stopping_observations(), True, False, 10)).outcome,
                         Outcome.PASSED)

    def test_calculated_distance_overflow_is_invalid_not_infinite(self):
        observations = stopping_observations()
        observations[1] = replace(observations[1], x_m=1e308)
        observations[2] = replace(observations[2], x_m=-1e308)
        result = evaluate_run(make_scenario(), RunEvidence(observations, True, False, 10))
        self.assertEqual(result.outcome, Outcome.INVALID)
        self.assertIsNone(result.metrics.distance_after_fault_m)

    def test_invalid_intervention_metadata_is_invalid(self):
        evidence = RunEvidence(stopping_observations(), True, False, 10)
        for changes in ({"stop_request_time_s": float("nan")}, {"stop_request_time_s": -1},
                        {"stop_request_time_s": 31}, {"stop_request_delivered": True},
                        {"stop_request_delivered": "yes"}):
            with self.subTest(changes=changes):
                self.assertEqual(evaluate_run(make_scenario(), replace(evidence, **changes)).outcome,
                                 Outcome.INVALID)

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
