"""Validate explicit A/B review evidence without claiming hardware attestation."""

import hashlib
import json
import math
import re

from .results import _reject_constant, _unique_object, serialize_result
from .runtime_identity import inspect_software


def identity(value):
    return "sha256:" + hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def result_identity(result):
    return "sha256:" + hashlib.sha256(serialize_result(result)).hexdigest()


def read_review(path):
    return json.loads(path.read_text(encoding="utf-8"),
                      object_pairs_hook=_unique_object, parse_constant=_reject_constant)


def _changes(a, b, path=""):
    if type(a) is not type(b):
        return {path}
    if isinstance(a, dict):
        changes = set()
        for key in a.keys() | b.keys():
            pointer = path + "/" + key.replace("~", "~0").replace("/", "~1")
            changes |= _changes(a[key], b[key], pointer) if key in a and key in b else {pointer}
        return changes
    # Lists are compared as a complete value, keeping the allowlist unambiguous.
    return {path} if a != b else set()


def review_pair(left, right, review):
    required = {"schema_version", "result_a", "result_b", "environment_a", "environment_b",
                "configuration_a", "configuration_b", "clock_a", "clock_b", "allowed_changes"}
    if (not isinstance(review, dict) or not required <= review.keys()
            or review.keys() - required - {"configuration_sources", "software_sources"}) \
            or type(review["schema_version"]) is not int \
            or review["schema_version"] != 1:
        raise ValueError("unsupported comparison review shape/version")
    reasons = []
    runtime_identities = {}
    if "software_sources" in review:
        sources = review["software_sources"]
        if not isinstance(sources, dict) or set(sources) != {"a", "b"}:
            raise ValueError("software_sources requires exact manifests for a and b")
        for side, result in (("a", left), ("b", right)):
            runtime_identities[side], _ = inspect_software(sources[side], result)
        if runtime_identities["a"] != runtime_identities["b"]:
            reasons.append("normalized runtime-code identities differ")
    for side, result in (("a", left), ("b", right)):
        if review["result_" + side] != result_identity(result):
            reasons.append(f"{side}: review is not bound to this result")
        environment = review["environment_" + side]
        if (not isinstance(environment, dict) or set(environment) != {"hardware_identity", "runtime_identity"}
                or any(not isinstance(value, str) or not re.fullmatch("sha256:[0-9a-f]{64}", value)
                       for value in environment.values())):
            raise ValueError("environment requires hardware_identity and runtime_identity SHA-256 values")
        configuration = review["configuration_" + side]
        if not isinstance(configuration, dict):
            raise ValueError("configuration snapshot must be an object")
        configuration_identity = identity(configuration)
        if "configuration_sources" in review:
            sources = review["configuration_sources"]
            if (not isinstance(sources, dict) or set(sources) != {"a", "b"}
                    or any(not isinstance(source, str) for source in sources.values())):
                raise ValueError("configuration_sources requires exact UTF-8 JSON text for a and b")
            parsed = json.loads(sources[side], object_pairs_hook=_unique_object, parse_constant=_reject_constant)
            if identity(parsed) != identity(configuration):
                reasons.append(f"{side}: raw configuration differs from snapshot")
            configuration_identity = "sha256:" + hashlib.sha256(sources[side].encode("utf-8")).hexdigest()
        if configuration_identity != result["provenance"]["configuration_identity"]:
            reasons.append(f"{side}: configuration snapshot identity mismatch")
        frames = review["clock_" + side]
        if not isinstance(frames, list) or len(frames) < 2:
            raise ValueError("clock trace requires at least two frames")
        previous, generation = None, None
        for frame in frames:
            if (not isinstance(frame, dict) or set(frame) != {"session_id", "epoch", "stamp_s"}
                    or not isinstance(frame["session_id"], str) or not frame["session_id"].strip()
                    or type(frame["epoch"]) is not int or frame["epoch"] < 0
                    or type(frame["stamp_s"]) not in (int, float) or not math.isfinite(frame["stamp_s"])):
                raise ValueError("invalid clock trace frame")
            current = (frame["session_id"], frame["epoch"])
            stamp = frame["stamp_s"]
            if generation is not None and current != generation:
                reasons.append(f"{side}: clock session/epoch changed")
            if (previous is not None and not 0 < stamp - previous <=
                    result["scenario"]["evaluation"]["max_observation_gap_s"]):
                reasons.append(f"{side}: clock stalled/regressed or exceeded sample gap")
            origin = result["clock"]["origin_s"]
            if origin is None or not origin <= stamp <= origin + result["scenario"]["timeout_s"]:
                reasons.append(f"{side}: clock outside result run window")
            previous, generation = stamp, current
    if review["environment_a"] != review["environment_b"]:
        reasons.append("environment hardware/runtime identities differ")
    allowed = review["allowed_changes"]
    if (not isinstance(allowed, list) or not allowed or any(not isinstance(path, str)
            or not re.fullmatch(r"(?:/(?:[^~/]|~[01])*)+", path) for path in allowed)
            or len(allowed) != len(set(allowed))):
        raise ValueError("allowed_changes requires unique exact JSON pointers")
    changes = _changes(review["configuration_a"], review["configuration_b"])
    if changes != set(allowed):
        reasons.append("configuration changes do not exactly match declared JSON pointers")
    return dict(status="failed" if reasons else "passed", reasons=list(dict.fromkeys(reasons)),
                review_sha256=identity(review), changed_paths=sorted(changes),
                runtime_code_identities=runtime_identities,
                scope="Recorded evidence only; hardware identity is collector-supplied and trace coverage is not proven")
