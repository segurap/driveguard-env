from contextlib import redirect_stdout, redirect_stderr
import hashlib
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from driveguard_core.cli import main
from driveguard_core.comparison_capture import capture_environment, prepare_review
from driveguard_core.comparison_review import identity, review_pair
from driveguard_core.results import save_result
from test_comparison_review import reviewed_pair


def retained_pair(root, variant=None):
    a, b, context = reviewed_pair()
    paths = []
    for side, result in (("a", a), ("b", b)):
        run = root / side
        (run / "backend").mkdir(parents=True)
        source = json.dumps(context["configuration_" + side], indent=2) + "\n"
        raw_identity = "sha256:" + hashlib.sha256(source.encode()).hexdigest()
        result["scenario"]["configuration_identity"] = raw_identity
        result["provenance"]["configuration_identity"] = raw_identity
        result["provenance"]["scenario_sha256"] = identity(result["scenario"])
        software = dict(sources={"code.py": "sha256:" + "a" * 64}, container_image="sha256:" + "b" * 64,
                        profile_sha256=raw_identity, inputs={"runtime-input": "sha256:" + "c" * 64},
                        python_version="fixture Python", backend_input_sha256={"runtime-code": "d" * 64},
                        backend_overlays={})
        runtime = dict(source_hashes=software["sources"], container_image=software["container_image"])
        hardware = dict(model="fixture only")
        environment = dict(schema_version=1, status="captured", issues=[], hardware=hardware, runtime=runtime,
                           environment=dict(hardware_identity=identity(hardware), runtime_identity=identity(runtime)))
        frames = context["clock_" + side]
        observations = [dict(timestamp_s=frame["stamp_s"] - result["clock"]["origin_s"])
                        for frame in frames]
        if variant == "missing_clock" and side == "b":
            frames = frames[:-1]
        if variant == "source_mismatch" and side == "b":
            software["sources"] = {}
        if variant == "incomplete" and side == "b":
            environment["status"] = "incomplete"
        (run / "configuration-source.json").write_bytes(source.encode("utf-8"))
        files = {"comparison-environment.json": environment, "software-manifest.json": software,
                 "backend/comparison-clock.json": frames,
                 "backend/baseline-evidence.json": dict(observations=observations)}
        for name, data in files.items():
            (run / name).write_text(json.dumps(data), encoding="utf-8")
        result["provenance"]["software_identity"] = "sha256:" + hashlib.sha256(
            (run / "software-manifest.json").read_bytes()).hexdigest()
        result["artifacts"] = [dict(path=str(path.relative_to(run)),
                                    sha256="sha256:" + hashlib.sha256(path.read_bytes()).hexdigest())
                               for path in sorted(run.rglob("*")) if path.is_file()]
        path = run / "result.json"
        save_result(path, result)
        paths.append(path)
    return a, b, paths


class CaptureTests(unittest.TestCase):
    @patch("driveguard_core.comparison_capture.platform.processor", return_value="fixture CPU")
    @patch("driveguard_core.comparison_capture.subprocess.run")
    def test_environment_inventory_is_bounded_and_driver_separate_from_hardware(self, run, processor):
        run.return_value = Mock(stdout="GPU, UUID, 12000 MiB, 123.4\n")
        result = capture_environment(dict(container_image="sha256:" + "a" * 64), {})
        self.assertEqual(result["status"], "captured")
        self.assertEqual(run.call_args.kwargs["timeout"], 10)
        run.return_value = Mock(stdout="GPU, UUID, 12000 MiB, 124.0\n")
        changed = capture_environment(dict(container_image="sha256:" + "a" * 64), {})
        self.assertEqual(result["environment"]["hardware_identity"], changed["environment"]["hardware_identity"])
        self.assertNotEqual(result["environment"]["runtime_identity"], changed["environment"]["runtime_identity"])

    @patch("driveguard_core.comparison_capture.subprocess.run", side_effect=subprocess.TimeoutExpired("probe", 10))
    def test_missing_gpu_returns_incomplete_capture(self, run):
        result = capture_environment(dict(container_image="sha256:" + "a" * 64), {})
        self.assertEqual(result["status"], "incomplete")
        self.assertTrue(result["issues"])

    def test_review_preparation_preserves_raw_profile_hash_and_covers_observations(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b, paths = retained_pair(Path(directory))
            review = prepare_review(*paths, ["/mrm/enabled"])
            checked = review_pair(a, b, review)
            self.assertEqual(checked["status"], "passed", checked)
            self.assertTrue(review["configuration_sources"]["a"].endswith("\n"))
            output = Path(directory) / "review.json"
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                self.assertEqual(main(["prepare-review", *map(str, paths), "--allowed-change", "/mrm/enabled",
                                       "--output", str(output)]), 0)
                self.assertTrue(output.is_file())

    def test_missing_inconsistent_and_incomplete_collector_evidence_rejected(self):
        for variant in ("missing_clock", "source_mismatch", "incomplete"):
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as directory:
                _, _, paths = retained_pair(Path(directory), variant)
                with self.assertRaises(ValueError):
                    prepare_review(*paths, ["/mrm/enabled"])

    def test_old_runs_and_tampered_snapshots_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            _, _, paths = retained_pair(Path(directory))
            (paths[1].parent / "configuration-source.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(ValueError):
                prepare_review(*paths, ["/mrm/enabled"])
