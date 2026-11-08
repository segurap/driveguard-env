"""Versioned, stack-neutral result serialization with fail-closed validation."""

from dataclasses import asdict
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile

from .evaluator import EvaluationResult, Outcome
from .scenario import Scenario, scenario_from_mapping


SCHEMA = json.loads(Path(__file__).with_name("result.schema.json").read_text(encoding="utf-8"))


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _validate(value, schema, path="result"):
    """Validate the subset of JSON Schema keywords used by our bundled schema."""
    if "anyOf" in schema:
        for choice in schema["anyOf"]:
            try:
                _validate(value, choice, path)
                return
            except ValueError:
                pass
        raise ValueError(f"{path} does not match an allowed shape")
    types = schema.get("type", [])
    types = [types] if isinstance(types, str) else types
    matches = {
        "null": value is None, "object": isinstance(value, dict),
        "array": isinstance(value, list), "string": isinstance(value, str),
        "integer": type(value) is int,
        "number": type(value) in (int, float), "boolean": type(value) is bool,
    }
    if types and not any(matches[kind] for kind in types):
        raise ValueError(f"{path} has an invalid type")
    if "const" in schema and value != schema["const"]:
        raise ValueError(f"{path} must equal {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path} has an unsupported value")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        if set(schema.get("required", [])) - value.keys():
            raise ValueError(f"{path} is missing required fields")
        if schema.get("additionalProperties") is False and value.keys() - properties.keys():
            raise ValueError(f"{path} has unknown fields")
        for key in value.keys() & properties.keys():
            _validate(value[key], properties[key], f"{path}.{key}")
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate(item, schema.get("items", {}), f"{path}[{index}]")
    if isinstance(value, str):
        if len(value.strip()) < schema.get("minLength", 0):
            raise ValueError(f"{path} must not be empty")
        if "pattern" in schema and not re.fullmatch(schema["pattern"], value):
            raise ValueError(f"{path} has an invalid format")
    if type(value) in (int, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} must be finite")
        if value < schema.get("minimum", -math.inf) or value <= schema.get("exclusiveMinimum", -math.inf):
            raise ValueError(f"{path} is outside its allowed range")


def validate_result(data: dict) -> None:
    _validate(data, SCHEMA)
    scenario = scenario_from_mapping(data["scenario"])
    provenance = data["provenance"]
    digest = "sha256:" + hashlib.sha256(_canonical(data["scenario"]).encode()).hexdigest()
    if provenance["scenario_sha256"] != digest:
        raise ValueError("result scenario digest mismatch")
    if provenance["configuration_identity"] != scenario.configuration_identity:
        raise ValueError("result configuration identity mismatch")
    fault = data["fault"]
    if (fault is None) != (scenario.fault is None):
        raise ValueError("result fault does not match scenario")
    if fault:
        expected = (scenario.fault.fault_type.value, scenario.fault.target_interface,
                    scenario.fault.activation_time_s, scenario.fault.duration_s, scenario.fault.delay_ms)
        actual = tuple(fault[key] for key in ("type", "target_interface", "requested_activation_s",
                                            "requested_duration_s", "requested_delay_ms"))
        if actual != expected:
            raise ValueError("result requested fault does not match scenario")
        start, end = fault["actual_activation_s"], fault["actual_deactivation_s"]
        if end is not None and (start is None or end < start):
            raise ValueError("result actual fault interval is invalid")
    quality = data["evidence_quality"]
    incomplete = bool(quality["issues"]) or data["clock"]["origin_s"] is None
    incomplete |= any(data["metrics"][key] is None for key in ("route_completed", "collision_detected"))
    incomplete |= bool(fault and (fault["actual_activation_s"] is None or fault["actual_deactivation_s"] is None))
    if quality["status"] == "complete" and incomplete:
        raise ValueError("result complete evidence is missing required observations")
    if data["outcome"] in ("passed", "failed") and quality["status"] != "complete":
        raise ValueError("result scored outcome requires complete evidence")
    if data["outcome"] == "passed" and data["metrics"]["collision_detected"]:
        raise ValueError("result pass contradicts collision evidence")
    if data["outcome"] == "passed":
        metrics = data["metrics"]
        if scenario.evaluation.require_route_completion and not metrics["route_completed"]:
            raise ValueError("result pass requires route completion")
        if fault and (metrics["time_to_stop_s"] is None or metrics["distance_after_fault_m"] is None
                      or metrics["time_to_stop_s"] > scenario.evaluation.max_time_to_stop_s
                      or metrics["distance_after_fault_m"] > scenario.evaluation.max_distance_after_fault_m):
            raise ValueError("result pass requires fault-response metrics within limits")


def build_result(*, run_id: str, scenario: Scenario, evaluation: EvaluationResult,
                 software_identity: str, map_identity: str, clock_origin_s: float | None,
                 actual_activation_s: float | None = None, actual_deactivation_s: float | None = None,
                 evidence_issues=(), artifacts=()) -> dict:
    snapshot = asdict(scenario)
    if snapshot["fault"] is not None:
        snapshot["fault"]["type"] = snapshot["fault"].pop("fault_type").value
    issues = list(evidence_issues)
    if clock_origin_s is None:
        issues.append("simulation clock origin unavailable")
    if any(getattr(evaluation.metrics, key) is None for key in ("route_completed", "collision_detected")):
        issues.append("route or collision evidence unavailable")
    fault = None
    if scenario.fault:
        definition = scenario.fault
        fault = dict(type=definition.fault_type.value, target_interface=definition.target_interface,
                     requested_activation_s=definition.activation_time_s, requested_duration_s=definition.duration_s,
                     requested_delay_ms=definition.delay_ms, actual_activation_s=actual_activation_s,
                     actual_deactivation_s=actual_deactivation_s)
        if actual_activation_s is None or actual_deactivation_s is None:
            issues.append("actual fault interval unavailable")
    elif actual_activation_s is not None or actual_deactivation_s is not None:
        raise ValueError("baseline cannot contain actual fault timing")
    outcome = evaluation.outcome
    if outcome is Outcome.INVALID and not issues:
        issues.append(evaluation.explanation)
    if issues and outcome is not Outcome.ABORTED:
        outcome = Outcome.INVALID
    data = dict(schema_version=1, run_id=run_id, scenario=snapshot,
                provenance=dict(scenario_sha256="sha256:" + hashlib.sha256(_canonical(snapshot).encode()).hexdigest(),
                                configuration_identity=scenario.configuration_identity,
                                software_identity=software_identity, map_identity=map_identity),
                clock=dict(domain=scenario.clock_domain, run_start=scenario.run_start, origin_s=clock_origin_s),
                fault=fault, metrics=asdict(evaluation.metrics), units=dict(time="s", distance="m", delay="ms"),
                evidence_quality=dict(status="incomplete" if issues else "complete", issues=issues),
                outcome=outcome.value, explanation="; ".join([evaluation.explanation, *issues]),
                artifacts=list(artifacts))
    validate_result(data)
    return data


def serialize_result(data: dict) -> bytes:
    """Produce stable UTF-8 JSON bytes; array order remains significant."""
    validate_result(data)
    return (json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def save_result(path: str | Path, data: dict) -> None:
    """Sync a sibling temporary file, then atomically replace the destination."""
    payload = serialize_result(data)
    destination = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=destination.parent,
                                         prefix=f".{destination.name}.", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"non-finite JSON constant: {value}")


def load_result(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    validate_result(data)
    return data
