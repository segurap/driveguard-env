"""Strict, Autoware-independent YAML scenario parsing and validation."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from pathlib import Path
from typing import Any, Mapping

import yaml


class FaultType(str, Enum):
    LIDAR_DROPOUT = "lidar_dropout"
    GNSS_LOSS = "gnss_loss"
    MESSAGE_DELAY = "message_delay"


@dataclass(frozen=True)
class Pose:
    x: float
    y: float
    z: float
    yaw: float


@dataclass(frozen=True)
class EvaluationCriteria:
    stop_speed_threshold_mps: float
    stopped_duration_s: float
    max_observation_gap_s: float
    max_time_to_stop_s: float
    max_distance_after_fault_m: float
    require_route_completion: bool


@dataclass(frozen=True)
class FaultDefinition:
    fault_type: FaultType
    target_interface: str
    activation_time_s: float
    duration_s: float
    delay_ms: float | None = None


@dataclass(frozen=True)
class Scenario:
    schema_version: int
    seed: int
    clock_domain: str
    run_start: str
    configuration_identity: str
    scenario_id: str
    autoware_configuration: str
    initial_pose: Pose
    destination: Pose
    timeout_s: float
    evaluation: EvaluationCriteria
    fault: FaultDefinition | None = None


def load_scenario(path: str | Path) -> Scenario:
    """Load and validate a scenario YAML file."""
    scenario_path = Path(path)
    try:
        with scenario_path.open(encoding="utf-8") as scenario_file:
            data = yaml.safe_load(scenario_file)
    except OSError as error:
        raise ValueError(f"Cannot read scenario file '{scenario_path}': {error}") from error
    except yaml.YAMLError as error:
        raise ValueError(f"Invalid YAML in scenario file '{scenario_path}': {error}") from error
    return scenario_from_mapping(data)


def scenario_from_mapping(data: Any) -> Scenario:
    """Parse a decoded YAML value into an immutable scenario model."""
    root = _mapping(data, "scenario")
    _check_keys(
        root,
        {"schema_version", "seed", "clock_domain", "run_start", "configuration_identity",
         "scenario_id", "autoware_configuration", "initial_pose", "destination", "timeout_s", "evaluation", "fault"},
        "scenario",
    )
    version = root.get("schema_version")
    if type(version) is not int or version != 1:
        raise ValueError("scenario.schema_version must be supported integer version 1")
    seed = root.get("seed")
    if type(seed) is not int or not 0 <= seed <= 2**32 - 1:
        raise ValueError("scenario.seed must be an integer between 0 and 4294967295")
    if root.get("clock_domain") != "simulation":
        raise ValueError("scenario.clock_domain must be simulation")
    if root.get("run_start") != "autonomous_ready":
        raise ValueError("scenario.run_start must be autonomous_ready")
    identity = _nonempty_string(root, "configuration_identity", "scenario")
    if (not identity.startswith("sha256:") or len(identity) != 71
            or any(character not in "0123456789abcdef" for character in identity[7:])):
        raise ValueError("scenario.configuration_identity must be sha256: followed by 64 lowercase hex digits")
    scenario = Scenario(
        schema_version=version,
        seed=seed,
        clock_domain="simulation",
        run_start="autonomous_ready",
        configuration_identity=identity,
        scenario_id=_nonempty_string(root, "scenario_id", "scenario"),
        autoware_configuration=_nonempty_string(root, "autoware_configuration", "scenario"),
        initial_pose=_parse_pose(root.get("initial_pose"), "initial_pose"),
        destination=_parse_pose(root.get("destination"), "destination"),
        timeout_s=_positive_number(root.get("timeout_s"), "timeout_s"),
        evaluation=_parse_evaluation(root.get("evaluation")),
        fault=None if root.get("fault") is None else _parse_fault(root["fault"]),
    )
    if scenario.fault and scenario.fault.activation_time_s + scenario.fault.duration_s > scenario.timeout_s:
        raise ValueError("fault schedule must end before or at scenario.timeout_s")
    return scenario


def _mapping(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a mapping")
    return value


def _check_keys(value: Mapping[str, Any], allowed: set[str], name: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        names = ", ".join(sorted(str(key) for key in unknown))
        raise ValueError(f"{name} has unknown field(s): {names}")


def _nonempty_string(value: Mapping[str, Any], key: str, name: str) -> str:
    result = value.get(key)
    if not isinstance(result, str) or not result.strip():
        raise ValueError(f"{name}.{key} must be a non-empty string")
    return result.strip()


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite number")
    return result


def _positive_number(value: Any, name: str) -> float:
    result = _number(value, name)
    if result <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return result


def _parse_pose(value: Any, name: str) -> Pose:
    pose = _mapping(value, name)
    _check_keys(pose, {"x", "y", "z", "yaw"}, name)
    return Pose(**{field: _number(pose.get(field), f"{name}.{field}") for field in ("x", "y", "z", "yaw")})


def _parse_evaluation(value: Any) -> EvaluationCriteria:
    criteria = _mapping(value, "evaluation")
    allowed = {
        "stop_speed_threshold_mps", "stopped_duration_s", "max_time_to_stop_s",
        "max_observation_gap_s", "max_distance_after_fault_m", "require_route_completion",
    }
    _check_keys(criteria, allowed, "evaluation")
    missing = allowed - set(criteria)
    if missing:
        raise ValueError(f"evaluation is missing required field(s): {', '.join(sorted(missing))}")
    route_completion = criteria["require_route_completion"]
    if not isinstance(route_completion, bool):
        raise ValueError("evaluation.require_route_completion must be a boolean")
    speed_threshold = _number(criteria["stop_speed_threshold_mps"], "evaluation.stop_speed_threshold_mps")
    if speed_threshold < 0:
        raise ValueError("evaluation.stop_speed_threshold_mps must not be negative")
    return EvaluationCriteria(
        stop_speed_threshold_mps=speed_threshold,
        stopped_duration_s=_positive_number(criteria["stopped_duration_s"], "evaluation.stopped_duration_s"),
        max_observation_gap_s=_positive_number(
            criteria["max_observation_gap_s"], "evaluation.max_observation_gap_s"
        ),
        max_time_to_stop_s=_positive_number(criteria["max_time_to_stop_s"], "evaluation.max_time_to_stop_s"),
        max_distance_after_fault_m=_positive_number(
            criteria["max_distance_after_fault_m"], "evaluation.max_distance_after_fault_m"
        ),
        require_route_completion=route_completion,
    )


def _parse_fault(value: Any) -> FaultDefinition:
    fault_data = _mapping(value, "fault")
    allowed = {"type", "target_interface", "activation_time_s", "duration_s", "delay_ms"}
    _check_keys(fault_data, allowed, "fault")
    try:
        fault_type = FaultType(_nonempty_string(fault_data, "type", "fault"))
    except ValueError as error:
        supported = ", ".join(item.value for item in FaultType)
        raise ValueError(f"fault.type must be one of: {supported}") from error
    activation_time = _number(fault_data.get("activation_time_s"), "fault.activation_time_s")
    if activation_time < 0:
        raise ValueError("fault.activation_time_s must not be negative")
    delay_ms = fault_data.get("delay_ms")
    if fault_type is FaultType.MESSAGE_DELAY:
        delay_ms = _positive_number(delay_ms, "fault.delay_ms")
    elif delay_ms is not None:
        raise ValueError("fault.delay_ms is only valid for message_delay")
    return FaultDefinition(
        fault_type=fault_type,
        target_interface=_nonempty_string(fault_data, "target_interface", "fault"),
        activation_time_s=activation_time,
        duration_s=_positive_number(fault_data.get("duration_s"), "fault.duration_s"),
        delay_ms=delay_ms,
    )
