import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from driveguard_core.artifacts import verify_artifacts
from driveguard_core.comparison import compare_runs
from driveguard_core.comparison_capture import prepare_review
from driveguard_core.comparison_review import result_identity, review_pair
from driveguard_core.runtime_identity import inspect_software
from test_comparison_capture import retained_pair


class RuntimeIdentityTests(unittest.TestCase):
    def test_different_profiles_compare_only_with_bound_runtime_manifests(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b, paths = retained_pair(Path(directory))
            self.assertNotEqual(a["provenance"]["software_identity"], b["provenance"]["software_identity"])
            self.assertFalse(compare_runs(a, b)["comparable"])
            review = prepare_review(*paths, ["/mrm/enabled"])
            result = compare_runs(a, b, verify_artifacts(a, paths[0].parent),
                                  verify_artifacts(b, paths[1].parent), review)
            self.assertTrue(result["comparable"], result["reasons"])
            self.assertEqual(result["review"]["runtime_code_identities"]["a"],
                             result["review"]["runtime_code_identities"]["b"])

    def test_code_inputs_dependencies_and_unknown_fields_remain_in_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b, paths = retained_pair(Path(directory))
            review = prepare_review(*paths, ["/mrm/enabled"])
            for key in ("sources", "inputs", "backend_input_sha256", "backend_overlays", "container_image",
                        "python_version", "future_runtime_field"):
                with self.subTest(key=key):
                    changed, changed_b = copy.deepcopy(review), copy.deepcopy(b)
                    manifest = json.loads(changed["software_sources"]["b"])
                    if key in ("sources", "inputs", "backend_input_sha256"):
                        first = next(iter(manifest[key]))
                        manifest[key][first] = "sha256:" + "e" * 64
                    elif key == "container_image":
                        manifest[key] = "sha256:" + "e" * 64
                    elif key == "backend_overlays":
                        manifest[key] = dict(library="changed")
                    else:
                        manifest[key] = "changed"
                    source = json.dumps(manifest)
                    changed["software_sources"]["b"] = source
                    changed_b["provenance"]["software_identity"] = "sha256:" + hashlib.sha256(source.encode()).hexdigest()
                    changed["result_b"] = result_identity(changed_b)
                    result = review_pair(a, changed_b, changed)
                    self.assertEqual(result["status"], "failed")
                    self.assertIn("normalized runtime-code identities differ", result["reasons"])

    def test_manifest_binding_profile_binding_and_required_fields_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b, paths = retained_pair(Path(directory))
            review = prepare_review(*paths, ["/mrm/enabled"])
            source = review["software_sources"]["b"]
            with self.assertRaises(ValueError):
                inspect_software(source + " ", b)
            for key in ("profile_sha256", "sources", "inputs", "backend_input_sha256", "container_image"):
                with self.subTest(key=key):
                    manifest, changed = json.loads(source), copy.deepcopy(b)
                    manifest.pop(key)
                    text = json.dumps(manifest)
                    changed["provenance"]["software_identity"] = "sha256:" + hashlib.sha256(text.encode()).hexdigest()
                    with self.assertRaises(ValueError):
                        inspect_software(text, changed)
