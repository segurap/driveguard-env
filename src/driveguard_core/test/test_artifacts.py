from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
import hashlib
import tempfile
import unittest

from driveguard_core.artifacts import artifact_path, verify_artifacts
from driveguard_core.cli import main
from driveguard_core.comparison import compare_runs
from driveguard_core.results import save_result
from test_comparison import pair


class ArtifactTests(unittest.TestCase):
    def prepared(self, root):
        result, _ = pair()
        path = root / "truth.json"
        path.write_bytes(b"retained truth")
        result["artifacts"] = [dict(path="truth.json", sha256="sha256:" + hashlib.sha256(path.read_bytes()).hexdigest())]
        return result, path

    def test_hash_check_detects_tampering_missing_and_duplicate_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result, path = self.prepared(root)
            self.assertEqual(verify_artifacts(result, root)["status"], "passed")
            path.write_bytes(b"changed truth")
            self.assertEqual(verify_artifacts(result, root)["status"], "failed")
            path.unlink()
            self.assertEqual(verify_artifacts(result, root)["status"], "failed")
            result, path = self.prepared(root)
            result["artifacts"].append(dict(result["artifacts"][0]))
            self.assertEqual(verify_artifacts(result, root)["verified_count"], 1)
            self.assertEqual(verify_artifacts(result, root)["status"], "failed")

    def test_cross_platform_absolute_and_parent_paths_rejected(self):
        for recorded in ("../secret", "sub/../../secret", "C:\\secret", "/secret", "\\\\host\\secret"):
            with self.subTest(recorded=recorded), self.assertRaises(ValueError):
                artifact_path(Path.cwd(), recorded)
        self.assertEqual(artifact_path(Path.cwd(), "sub\\truth.json"), Path.cwd() / "sub" / "truth.json")

    def test_empty_manifest_and_mismatched_audit_fail_comparison(self):
        a, b = pair()
        a["artifacts"] = []
        self.assertEqual(verify_artifacts(a, Path.cwd())["status"], "failed")
        audit = dict(run_id=a["run_id"], status="passed", verified=[])
        result = compare_runs(a, b, audit, None)
        self.assertFalse(result["comparable"])
        self.assertTrue(all(row["delta_b_minus_a"] is None for row in result["metrics"]))

    def test_cli_audit_protects_source_and_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result, truth = self.prepared(root)
            source, output = root / "result.json", root / "audit.json"
            save_result(source, result)
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                self.assertEqual(main(["verify-artifacts", str(source), "--output", str(output)]), 0)
                before = truth.read_bytes()
                self.assertEqual(main(["verify-artifacts", str(source), "--output", str(truth)]), 4)
                self.assertEqual(truth.read_bytes(), before)
                self.assertEqual(main(["verify-artifacts", str(source), "--output", str(source)]), 4)
                truth.write_bytes(b"tampered")
                self.assertEqual(main(["verify-artifacts", str(source), "--output", str(output)]), 1)

    def test_comparison_byte_checks_fail_closed_after_tampering(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            a, truth = self.prepared(root)
            _, b = pair()
            b["artifacts"] = list(a["artifacts"])
            audit_a, audit_b = verify_artifacts(a, root), verify_artifacts(b, root)
            self.assertTrue(compare_runs(a, b, audit_a, audit_b)["comparable"])
            truth.write_bytes(b"tampered")
            result = compare_runs(a, b, audit_a, verify_artifacts(b, root))
            self.assertFalse(result["comparable"])
            self.assertIsNone(result["metrics"][0]["delta_b_minus_a"])
