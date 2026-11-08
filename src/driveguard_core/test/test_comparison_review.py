import copy
from contextlib import redirect_stdout, redirect_stderr
import hashlib
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from driveguard_core.cli import main
from driveguard_core.comparison import compare_runs
from driveguard_core.comparison_review import identity, result_identity, review_pair
from driveguard_core.results import save_result
from test_comparison import pair


def reviewed_pair():
    a, b = pair()
    configurations = [dict(mrm=dict(enabled=False), vehicle="same"), dict(mrm=dict(enabled=True), vehicle="same")]
    for result, config in zip((a, b), configurations):
        result["scenario"]["configuration_identity"] = identity(config)
        result["provenance"]["configuration_identity"] = identity(config)
        result["provenance"]["scenario_sha256"] = identity(result["scenario"])
    environment = dict(hardware_identity="sha256:" + "a" * 64, runtime_identity="sha256:" + "b" * 64)
    review = dict(schema_version=1, result_a=result_identity(a), result_b=result_identity(b),
                  environment_a=environment, environment_b=dict(environment),
                  configuration_a=configurations[0], configuration_b=configurations[1],
                  allowed_changes=["/mrm/enabled"])
    for side, result in (("a", a), ("b", b)):
        review["clock_" + side] = [dict(session_id=side, epoch=0, stamp_s=result["clock"]["origin_s"] + delta)
                                    for delta in (0, 0.1, 0.2)]
    return a, b, review


class ReviewTests(unittest.TestCase):
    def test_bound_review_passes_without_mutating_inputs(self):
        a, b, review = reviewed_pair()
        before = copy.deepcopy(review)
        result = review_pair(a, b, review)
        self.assertEqual(result["status"], "passed", result)
        self.assertEqual(result["changed_paths"], ["/mrm/enabled"])
        self.assertEqual(before, review)
        self.assertFalse(compare_runs(a, b, review=review)["comparable"])

    def test_environment_and_result_binding_mismatch_rejected(self):
        for kind in ("hardware_identity", "runtime_identity", "result"):
            with self.subTest(kind=kind):
                a, b, review = reviewed_pair()
                if kind == "result":
                    review["result_b"] = "sha256:" + "f" * 64
                else:
                    review["environment_b"][kind] = "sha256:" + "f" * 64
                self.assertEqual(review_pair(a, b, review)["status"], "failed")

    def test_snapshot_and_allowlist_mismatch_rejected(self):
        for kind in ("snapshot", "undeclared", "unused"):
            with self.subTest(kind=kind):
                a, b, review = reviewed_pair()
                if kind == "snapshot":
                    review["configuration_b"]["vehicle"] = "different"
                else:
                    review["allowed_changes"] = ["/vehicle"] if kind == "undeclared" else ["/mrm/enabled", "/vehicle"]
                self.assertEqual(review_pair(a, b, review)["status"], "failed")

    def test_stall_regression_gap_epoch_and_session_changes_rejected(self):
        for kind in ("stall", "regression", "gap", "epoch", "session", "origin"):
            with self.subTest(kind=kind):
                a, b, review = reviewed_pair()
                frame = review["clock_b"][1]
                if kind in ("epoch", "session"):
                    frame["epoch" if kind == "epoch" else "session_id"] = 1 if kind == "epoch" else "other"
                else:
                    frame["stamp_s"] = b["clock"]["origin_s"] + dict(stall=0, regression=-0.1, gap=1, origin=-1)[kind]
                self.assertEqual(review_pair(a, b, review)["status"], "failed")

    def test_malformed_review_rejected(self):
        for kind in ("unknown", "version", "environment", "boolean_epoch", "duplicate_pointer", "pointer"):
            with self.subTest(kind=kind):
                a, b, review = reviewed_pair()
                if kind == "unknown":
                    review["extra"] = True
                elif kind == "version":
                    review["schema_version"] = True
                elif kind == "environment":
                    review["environment_b"] = {}
                elif kind == "boolean_epoch":
                    review["clock_b"][0]["epoch"] = False
                else:
                    review["allowed_changes"] = ["/mrm/enabled"] * 2 if kind == "duplicate_pointer" else ["/bad~escape"]
                with self.assertRaises(ValueError):
                    review_pair(a, b, review)

    def test_cli_review_verifies_bytes_and_retains_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            a, b, review = reviewed_pair()
            truth = root / "truth.json"
            truth.write_bytes(b"fixture only")
            for result in (a, b):
                result["artifacts"] = [dict(path="truth.json", sha256="sha256:" + hashlib.sha256(truth.read_bytes()).hexdigest())]
            review["result_a"], review["result_b"] = result_identity(a), result_identity(b)
            left, right, context, output = (root / name for name in ("a.json", "b.json", "review.json", "comparison.json"))
            save_result(left, a)
            save_result(right, b)
            context.write_text(json.dumps(review), encoding="utf-8")
            args = ["compare", str(left), str(right), "--review", str(context), "--format", "json", "--output", str(output)]
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                self.assertEqual(main(args), 0)
                self.assertEqual(json.loads(output.read_text())["review"]["status"], "passed")
                truth.write_bytes(b"tampered")
                self.assertEqual(main(args), 2)
                self.assertFalse(json.loads(output.read_text())["comparable"])
                self.assertEqual(main(args[:-1] + [str(context)]), 4)
