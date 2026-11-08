from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from driveguard_core.capture import BaselineCapture, save_capture
from driveguard_core.cli import read_evidence
from driveguard_core.evaluator import evaluate_run
from driveguard_core.results import build_result, load_result, save_result
from driveguard_core.scenario import scenario_from_mapping
from test_scenario import valid_scenario


FRAME = json.loads((Path(__file__).parents[1] / "fixtures/truth-frame.json").read_text(encoding="utf-8"))


def topics(stamp=100.0, received=10.0, sequence=1, **changes):
    frame = deepcopy(FRAME)
    sec = int(stamp)
    nano = round((stamp - sec) * 10**9)
    frame.update(stamp_sec=sec, stamp_nanosec=nano, sequence=sequence, **changes)
    return {
        "/clock": {"last_monotonic": received, "last_sample": {"clock": {"sec": sec, "nanosec": nano}}},
        "/driveguard/ground_truth": {"last_monotonic": received, "last_sample": {"data": json.dumps(frame)}},
    }


class CaptureTests(unittest.TestCase):
    def capture(self):
        return BaselineCapture(10.0, topics())

    def result(self, capture):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "baseline-evidence.json"
            report = {}
            save_capture(capture, path, report)
            evidence, end, issues = read_evidence(path)
            self.assertIsNone(end)
            scenario = scenario_from_mapping(valid_scenario())
            data = build_result(
                run_id="producer-test", scenario=scenario, evaluation=evaluate_run(scenario, evidence),
                software_identity="sha256:" + "b" * 64, map_identity="sha256:" + "c" * 64,
                clock_origin_s=report["clock_origin_s"], evidence_issues=issues)
            result_path = Path(directory) / "result.json"
            save_result(result_path, data)
            return load_result(result_path)

    def populated(self, **changes):
        capture = self.capture()
        for i in range(1, 5):
            capture.update(topics(100 + i / 4, 10 + i / 4, i + 1, **changes), 10 + i / 4)
        return capture

    def test_cached_readiness_excluded_and_first_fresh_clock_sets_origin(self):
        capture = self.capture()
        capture.update(topics(), 10.1)
        self.assertIsNone(capture.monitor.origin_s)
        self.assertEqual(capture.monitor.observations, [])
        capture.update(topics(100.25, 10.25, 2), 10.25)
        self.assertEqual(capture.monitor.origin_s, 100.25)
        self.assertEqual(capture.monitor.observations[0]["timestamp_s"], 0)
        capture.update(topics(100.25, 10.25, 2), 10.3)
        self.assertEqual(len(capture.monitor.observations), 1)

    def test_complete_goal_round_trips_through_actual_reader_evaluator_writer(self):
        capture = self.populated()
        capture.goal_completed()
        data = self.result(capture)
        self.assertEqual(data["outcome"], "passed")
        self.assertEqual(data["evidence_quality"], {"status": "complete", "issues": []})
        self.assertEqual(data["clock"]["origin_s"], 100.25)
        self.assertIsNone(data["metrics"]["time_to_stop_s"])
        self.assertIsNone(data["metrics"]["stop_request_time_s"])

    def test_complete_collision_and_incomplete_goal_fail(self):
        for changes in ({}, {"collision_seen_in_epoch": True}):
            capture = self.populated(**changes)
            if changes:
                capture.goal_completed()
            self.assertEqual(self.result(capture)["outcome"], "failed")

    def test_stale_missing_or_frozen_clock_invalidates(self):
        capture = self.populated()
        capture.update(topics(101, 11, 5), 11.6)
        capture.goal_completed()
        self.assertEqual(self.result(capture)["outcome"], "invalid")
        empty = self.capture()
        empty.update({}, 10.6)
        self.assertEqual(self.result(empty)["outcome"], "invalid")
        frozen = self.capture()
        for i in range(1, 5):
            frozen.update(topics(100, 10 + i / 4, i + 1), 10 + i / 4)
        self.assertTrue(any("not advancing" in issue for issue in frozen.monitor.issues))
        self.assertEqual(self.result(frozen)["outcome"], "invalid")

    def test_epoch_reordering_gap_unqualified_and_clock_mismatch_invalid(self):
        changes = [
            topics(101.25, 11.25, 6, epoch=1),
            topics(101.25, 11.25, 1),
            topics(102, 11.25, 6),
            topics(101.25, 11.25, 6, collision_truth_qualified=False),
        ]
        mismatched = topics(101.25, 11.25, 6)
        mismatched["/clock"]["last_sample"]["clock"]["sec"] = 103
        changes.append(mismatched)
        for values in changes:
            with self.subTest(values=values):
                capture = self.populated()
                capture.update(values, 11.25)
                capture.goal_completed()
                self.assertEqual(self.result(capture)["outcome"], "invalid")

    def test_stop_request_preserves_abort_even_without_observations(self):
        for populated in (False, True):
            capture = self.populated() if populated else self.capture()
            capture.request_stop()
            capture.stop_delivered(False)
            data = self.result(capture)
            self.assertEqual(data["outcome"], "aborted")
            if populated:
                self.assertEqual(data["metrics"]["stop_request_time_s"], 0.75)
                self.assertFalse(data["metrics"]["stop_request_delivered"])
            else:
                self.assertIsNone(data["metrics"]["stop_request_time_s"])
                self.assertIsNone(data["metrics"]["stop_request_delivered"])

    def test_truth_before_initial_clock_is_outside_run_not_fabricated_origin(self):
        capture = self.capture()
        values = topics(100.25, 10.25, 2)
        values["/clock"] = topics()["/clock"]
        capture.update(values, 10.25)
        self.assertIsNone(capture.monitor.origin_s)
        self.assertEqual(capture.monitor.observations, [])
        capture.update(topics(100.5, 10.5, 3), 10.5)
        self.assertEqual(capture.monitor.origin_s, 100.5)
        self.assertEqual(capture.monitor.issues, [])

    def test_never_started_capture_exports_explicit_missing_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "baseline-evidence.json"
            report = {}
            save_capture(None, path, report)
            evidence, _, issues = read_evidence(path)
            self.assertIsNone(report["clock_origin_s"])
            self.assertEqual(evidence.observations, [])
            self.assertIsNone(evidence.collision_detected)
            self.assertIn("autonomous active-window capture never started", issues)

    def test_capture_write_failure_surfaces(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(OSError):
                save_capture(self.populated(), Path(directory), {})


if __name__ == "__main__":
    unittest.main()
