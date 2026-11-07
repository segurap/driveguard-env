from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from driveguard_core.cli import main
from driveguard_core.results import load_result, serialize_result


PACKAGE = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def call(self, args):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return main(args)

    def test_four_scenario_fixtures_produce_repeatable_valid_results(self):
        for name in ("baseline", "gnss_loss", "lidar_dropout", "message_delay"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                scenario = PACKAGE / "scenarios" / (name + ".yaml")
                evidence = PACKAGE / "fixtures" / ("baseline.json" if name == "baseline" else "fault.json")
                path = Path(directory) / "result.json"
                self.assertEqual(self.call(["validate-scenario", str(scenario)]), 0)
                args = ["evaluate", str(scenario), str(evidence), "--output", str(path),
                        "--run-id", "fixture", "--software-identity", "sha256:" + "b" * 64,
                        "--map-identity", "sha256:" + "c" * 64, "--clock-origin-s", "100"]
                self.assertEqual(self.call(args), 0)
                first = path.read_bytes()
                self.assertEqual(first, serialize_result(load_result(path)))
                self.assertEqual(self.call(args), 0)
                self.assertEqual(path.read_bytes(), first)
                if name == "baseline":
                    self.assertIsNone(load_result(path)["metrics"]["time_to_stop_s"])

    def test_bad_input_has_useful_nonzero_exit(self):
        self.assertEqual(self.call(["validate-scenario", "missing.yaml"]), 4)

    def test_report_preserves_verdict_units_and_missing_metrics(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence = json.loads((PACKAGE / "fixtures/baseline.json").read_text())
            source, result, report = (root / name for name in ("evidence.json", "result.json", "scorecard.md"))
            for updates, outcome in (({}, "passed"), ({"collision_detected": True}, "failed"),
                                     ({"collision_detected": None}, "invalid"),
                                     ({"operator_aborted": True}, "aborted")):
                with self.subTest(outcome=outcome):
                    source.write_text(json.dumps(dict(evidence, **updates)), encoding="utf-8")
                    self.call(["evaluate", str(PACKAGE / "scenarios/baseline.yaml"), str(source),
                               "--output", str(result), "--run-id", "fixture|<unsafe>",
                               "--software-identity", "sha256:" + "b" * 64,
                               "--map-identity", "sha256:" + "c" * 64, "--clock-origin-s", "100"])
                    before = result.read_bytes()
                    args = ["report", str(result), "--output", str(report)]
                    self.assertEqual(self.call(args), 0)
                    rendered = report.read_text(encoding="utf-8")
                    self.assertIn(f"| Outcome | {outcome} |", rendered)
                    self.assertIn("| Time to stop (s) | N/A |", rendered)
                    self.assertIn("fixture&#124;&lt;unsafe&gt;", rendered)
                    self.assertIn("sha256:" + "b" * 64, rendered)
                    self.assertIn("No artifacts recorded", rendered)
                    self.assertEqual(before, result.read_bytes())
                    self.assertEqual(self.call(args), 0)
                    self.assertEqual(rendered, report.read_text(encoding="utf-8"))

    def test_report_rejects_corrupt_input_without_replacing_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "bad.json", Path(directory) / "report.md"
            source.write_text('{"outcome":"passed","outcome":"failed"}', encoding="utf-8")
            output.write_text("previous report", encoding="utf-8")
            self.assertEqual(self.call(["report", str(source), "--output", str(output)]), 4)
            self.assertEqual(output.read_text(), "previous report")
            before = source.read_bytes()
            self.assertEqual(self.call(["report", str(source), "--output", str(source)]), 4)
            self.assertEqual(before, source.read_bytes())

    def test_evaluation_outcome_exit_codes(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            evidence = json.loads((PACKAGE / "fixtures/baseline.json").read_text())
            path = Path(directory) / "evidence.json"
            output = Path(directory) / "result.json"
            args = ["evaluate", str(PACKAGE / "scenarios/baseline.yaml"), str(path),
                    "--output", str(output), "--run-id", "exits", "--software-identity", "sha256:" + "b" * 64,
                    "--map-identity", "sha256:" + "c" * 64, "--clock-origin-s", "100"]
            for updates, code in (({"collision_detected": True}, 1),
                                  ({"collision_detected": None}, 2),
                                  ({"operator_aborted": True}, 3)):
                path.write_text(json.dumps(dict(evidence, **updates)), encoding="utf-8")
                self.assertEqual(self.call(args), code)
                self.assertTrue(output.is_file())
