"""Separate the profile digest from an otherwise fully retained software manifest."""

import hashlib
import json
import re

from .results import _reject_constant, _unique_object


def inspect_software(source, result):
    if not isinstance(source, str):
        raise ValueError("software source must be exact UTF-8 JSON text")
    actual = "sha256:" + hashlib.sha256(source.encode("utf-8")).hexdigest()
    if actual != result["provenance"]["software_identity"]:
        raise ValueError("software manifest identity mismatch")
    manifest = json.loads(source, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    required = {"profile_sha256", "inputs", "sources", "python_version", "backend_input_sha256",
                "backend_overlays", "container_image"}
    if not isinstance(manifest, dict) or not required <= manifest.keys():
        raise ValueError("software manifest lacks runtime identity fields")
    if manifest["profile_sha256"] != result["provenance"]["configuration_identity"]:
        raise ValueError("software manifest profile differs from result configuration")
    for key in ("inputs", "sources", "backend_input_sha256"):
        pattern = r"(?:sha256:)?[0-9a-f]{64}" if key == "backend_input_sha256" else r"sha256:[0-9a-f]{64}"
        if not isinstance(manifest[key], dict) or not manifest[key] or any(
                not isinstance(value, str) or not re.fullmatch(pattern, value)
                for value in manifest[key].values()):
            raise ValueError("software manifest requires nonempty hashed " + key)
    if (not isinstance(manifest["python_version"], str) or not manifest["python_version"].strip()
            or not isinstance(manifest["backend_overlays"], dict)
            or not isinstance(manifest["container_image"], str)
            or not re.fullmatch("sha256:[0-9a-f]{64}", manifest["container_image"])):
        raise ValueError("software manifest runtime fields invalid")
    normalized = {key: value for key, value in manifest.items() if key != "profile_sha256"}
    encoded = json.dumps(normalized, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return "sha256:" + hashlib.sha256(encoded).hexdigest(), manifest
