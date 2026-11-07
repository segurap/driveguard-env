from contextlib import redirect_stdout, redirect_stderr
from dataclasses import replace
from io import StringIO
from pathlib import Path
import copy
import csv
import tempfile
import unittest

from driveguard_core.cli import main, read_evidence
from driveguard_core.comparison import compare_runs, render_comparison
from driveguard_core.evaluator import evaluate_run
from driveguard_core.results import build_result, save_result
from driveguard_core.scenario import load_scenario


PACKAGE = Path(__file__).resolve().parents[1]


def pair(name="baseline", **changes):
    scenario = load_scenario(PACKAGE / "scenarios" / (name + ".yaml"))
    evidence, end, _ = read_evidence(PACKAGE / "fixtures" / ("baseline.json" if name == "baseline" else "fault.json"))
    results = []
    for index in range(2):
        selected = replace(scenario, autoware_configuration="A" if index == 0 else "B",
                           configuration_identity="sha256:" + str(index + 1) * 64,
                           **(changes if index else {}))
        results.append(build_result(
            run_id="fixture-" + str(index), scenario=selected, evaluation=evaluate_run(selected, evidence),
            software_identity="sha256:" + "a" * 64, map_identity="sha256:" + "b" * 64,
            clock_origin_s=100 + index, actual_activation_s=evidence.actual_fault_activation_s,
            actual_deactivation_s=end, artifacts=[dict(path="fixture-only.json", sha256="sha256:" + "c" * 64)]))
    return results


class ComparisonTests(unittest.TestCase):
    def test_baseline_and_three_faults_compare_without_changing_inputs(self):
        for name in ("baseline", "gnss_loss", "lidar_dropout", "message_delay"):
            with self.subTest(name=name):
                a, b = pair(name)
                before = copy.deepcopy((a, b))
                result = compare_runs(a, b)
                self.assertTrue(result["comparable"], result["reasons"])
                self.assertEqual(before, (a, b))
                delta = result["metrics"][0]["delta_b_minus_a"]
                self.assertEqual(delta, None if name == "baseline" else 0)
                self.assertIsNone(result["metrics"][2]["delta_b_minus_a"])

    def test_scenario_mismatches_suppress_all_deltas(self):
        for changes in ({"seed": 9}, {"timeout_s": 181}, {"scenario_id": "different"}):
            with self.subTest(changes=changes):
                result = compare_runs(*pair(**changes))
                self.assertFalse(result["comparable"])
                self.assertTrue(all(row["delta_b_minus_a"] is None for row in result["metrics"]))

    def test_pin_missing_evidence_and_duplicate_run_rejected(self):
        for kind in ("software", "map", "artifacts", "run", "incomplete", "same_configuration"):
            with self.subTest(kind=kind):
                a, b = pair()
                if kind in ("software", "map"):
                    b["provenance"][kind + "_identity"] = "sha256:" + "d" * 64
                elif kind == "artifacts":
                    b["artifacts"] = []
                elif kind == "run":
                    b["run_id"] = a["run_id"]
                elif kind == "incomplete":
                    b["outcome"] = "invalid"
                    b["evidence_quality"] = dict(status="incomplete", issues=["missing truth"])
                else:
                    b = copy.deepcopy(a)
                    b["run_id"] = "different"
                self.assertFalse(compare_runs(a, b)["comparable"])

    def test_corrupt_scenario_hash_rejected(self):
        a, b = pair()
        b["scenario"]["seed"] += 1
        with self.assertRaises(ValueError):
            compare_runs(a, b)

    def test_exports_keep_units_and_escape_user_fields(self):
        a, b = pair()
        a["run_id"] = "=formula|<tag>"
        result = compare_runs(a, b)
        text = render_comparison(result)
        self.assertIn("&#124;&lt;tag&gt;", text)
        self.assertIn("time_to_stop_s | s | N/A", text)
        rows = list(csv.reader(StringIO(render_comparison(result, "csv"))))
        self.assertEqual(rows[1][2], "'=formula|<tag>")
        self.assertEqual(rows[1][-1], "N/A")

    def test_cli_exports_noncomparable_and_protects_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b = pair(seed=9)
            left, right, output = (Path(directory) / name for name in ("a.json", "b.json", "comparison.md"))
            save_result(left, a)
            save_result(right, b)
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                self.assertEqual(main(["compare", str(left), str(right), "--output", str(output)]), 2)
                self.assertIn("Comparable: False", output.read_text())
                before = left.read_bytes()
                self.assertEqual(main(["compare", str(left), str(right), "--output", str(left)]), 4)
                self.assertEqual(before, left.read_bytes())
