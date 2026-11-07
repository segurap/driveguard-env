from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from driveguard_core import build_result, evaluate_run, load_result, save_result, serialize_result, validate_result
from driveguard_core.evaluator import RunEvidence
from driveguard_core.scenario import scenario_from_mapping
from test_evaluator import make_scenario, stopping_observations
from test_scenario import valid_scenario


class ResultContractTests(unittest.TestCase):
    def result(self, fault=False, **changes):
        scenario = make_scenario() if fault else scenario_from_mapping(valid_scenario())
        evidence = RunEvidence(stopping_observations(), True, False,
                               actual_fault_activation_s=10 if fault else None)
        options = dict(run_id="run-1", scenario=scenario, evaluation=evaluate_run(scenario, evidence),
                       software_identity="sha256:" + "b" * 64, map_identity="sha256:" + "c" * 64,
                       clock_origin_s=100.0)
        if fault:
            options.update(actual_activation_s=10, actual_deactivation_s=12)
        options.update(changes)
        return build_result(**options)

    def test_baseline_round_trip(self):
        data = self.result()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.json"
            save_result(path, data)
            self.assertEqual(load_result(path), data)
        self.assertEqual(data["outcome"], "passed")
        self.assertIsNone(data["fault"])

    def test_fault_records_requested_and_actual_interval_and_units(self):
        data = self.result(fault=True)
        self.assertEqual(data["fault"]["requested_activation_s"], 10)
        self.assertEqual(data["fault"]["actual_deactivation_s"], 12)
        self.assertEqual(data["metrics"]["time_to_stop_s"], 2)
        self.assertEqual(data["units"], dict(time="s", distance="m", delay="ms"))

    def test_missing_evidence_invalidates_pass(self):
        for changes in ({"clock_origin_s": None}, {"evidence_issues": ["missing truth"]}):
            data = self.result(**changes)
            self.assertEqual(data["outcome"], "invalid")
            self.assertEqual(data["evidence_quality"]["status"], "incomplete")
        self.assertEqual(self.result(fault=True, actual_deactivation_s=None)["outcome"], "invalid")

    def test_abort_precedence_is_preserved(self):
        scenario = scenario_from_mapping(valid_scenario())
        evaluation = evaluate_run(scenario, RunEvidence([], None, None, operator_aborted=True))
        data = self.result(evaluation=evaluation, clock_origin_s=None)
        self.assertEqual(data["outcome"], "aborted")
        self.assertEqual(data["evidence_quality"]["status"], "incomplete")

    def test_rejects_malformed_or_contradictory_results(self):
        original = self.result(fault=True)
        mutations = [
            lambda d: d.update(schema_version=True),
            lambda d: d.update(schema_version=2),
            lambda d: d.pop("provenance"),
            lambda d: d.update(extra=1),
            lambda d: d["metrics"].update(time_to_stop_s=float("nan")),
            lambda d: d["metrics"].update(distance_after_fault_m=-1),
            lambda d: d["metrics"].update(route_completed=False),
            lambda d: d["metrics"].update(collision_detected=True),
            lambda d: d["metrics"].update(time_to_stop_s=None),
            lambda d: d["provenance"].update(map_identity="unverified"),
            lambda d: d["scenario"].update(seed=1),
            lambda d: d["fault"].update(requested_duration_s=3),
            lambda d: d["fault"].update(actual_deactivation_s=9),
            lambda d: d["fault"].update(actual_activation_s=None),
            lambda d: d["evidence_quality"].update(status="incomplete"),
            lambda d: d.update(artifacts=[{"path": "log.txt", "sha256": "bad"}]),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(case=index):
                data = deepcopy(original)
                mutate(data)
                with self.assertRaises(ValueError):
                    validate_result(data)

    def test_failed_and_invalid_outcomes_round_trip(self):
        for outcome in ("failed", "invalid"):
            data = self.result()
            data["outcome"] = outcome
            validate_result(data)

    def test_baseline_rejects_injected_timing(self):
        with self.assertRaisesRegex(ValueError, "baseline"):
            self.result(actual_activation_s=1)

    def test_serialization_is_independent_of_object_key_order(self):
        def reverse_keys(value):
            if isinstance(value, dict):
                return {key: reverse_keys(item) for key, item in reversed(list(value.items()))}
            if isinstance(value, list):
                return [reverse_keys(item) for item in value]
            return value
        data = self.result()
        data["explanation"] = "Stopped near caf\u00e9."
        payload = serialize_result(data)
        self.assertEqual(payload, serialize_result(reverse_keys(data)))
        self.assertIn("caf\u00e9".encode(), payload)
        self.assertTrue(payload.endswith(b"\n"))
        self.assertNotIn(b"\r", payload)

    def test_atomic_replacement_writes_complete_new_result(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.json"
            save_result(path, self.result())
            updated = self.result(run_id="run-2")
            save_result(path, updated)
            self.assertEqual(path.read_bytes(), serialize_result(updated))
            self.assertEqual(load_result(path), updated)
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_interrupted_writes_preserve_old_result_and_clean_temporary_files(self):
        for operation, error in (("fsync", OSError("disk full")),
                                 ("replace", OSError("replacement denied")),
                                 ("fsync", KeyboardInterrupt())):
            for existing in (False, True):
                with self.subTest(operation=operation, error=type(error), existing=existing):
                    with tempfile.TemporaryDirectory() as directory:
                        path = Path(directory) / "result.json"
                        if existing:
                            save_result(path, self.result())
                        original = path.read_bytes() if existing else None
                        with patch(f"driveguard_core.results.os.{operation}", side_effect=error):
                            with self.assertRaises(type(error)):
                                save_result(path, self.result(run_id="replacement"))
                        if existing:
                            self.assertEqual(path.read_bytes(), original)
                            self.assertEqual(load_result(path)["run_id"], "run-1")
                        else:
                            self.assertFalse(path.exists())
                        self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_invalid_result_does_not_touch_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.json"
            save_result(path, self.result())
            original = path.read_bytes()
            invalid = self.result()
            invalid["metrics"]["distance_after_fault_m"] = float("nan")
            with self.assertRaises(ValueError):
                save_result(path, invalid)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_load_rejects_duplicate_nonfinite_and_truncated_json(self):
        for content in ('{"schema_version":1,"schema_version":2}', '{"value":NaN}',
                        '{"value":Infinity}', '{"schema_version":'):
            with self.subTest(content=content):
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "result.json"
                    path.write_text(content, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        load_result(path)
