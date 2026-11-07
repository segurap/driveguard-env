"""Independent run scoring from simulator-derived vehicle observations."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Sequence

from .scenario import Scenario


class Outcome(str, Enum):
    PASSED = "passed"
    FAILED = "failed"
    ABORTED = "aborted"
    INVALID = "invalid"


@dataclass(frozen=True)
class VehicleObservation:
    """One simulator-ground-truth vehicle sample, using a monotonic run clock."""

    timestamp_s: float
    x_m: float
    y_m: float
    speed_mps: float


@dataclass(frozen=True)
class RunEvidence:
    observations: Sequence[VehicleObservation]
    route_completed: bool | None
    collision_detected: bool | None
    actual_fault_activation_s: float | None = None
    operator_aborted: bool = False
    stop_request_time_s: float | None = None
    stop_request_delivered: bool | None = None


@dataclass(frozen=True)
class RunMetrics:
    time_to_stop_s: float | None
    distance_after_fault_m: float | None
    route_completed: bool | None
    collision_detected: bool | None
    stop_request_time_s: float | None
    stop_request_delivered: bool | None


@dataclass(frozen=True)
class EvaluationResult:
    outcome: Outcome
    metrics: RunMetrics
    explanation: str


def evaluate_run(scenario: Scenario, evidence: RunEvidence) -> EvaluationResult:
    """Score a run without using autonomy-stack diagnostics as pass/fail inputs.

    An operator abort always remains ``aborted``. A fault run is invalid unless
    actual injection timing and enough simulator evidence are available to
    evaluate the configured stop window.
    """
    observations = tuple(evidence.observations)
    issues = _evidence_issues(scenario, evidence, observations)
    metrics = _metrics(scenario, evidence, () if issues else observations)
    if any(value is not None and not _finite_number(value)
           for value in (metrics.time_to_stop_s, metrics.distance_after_fault_m)):
        issues.append("calculated metrics contain non-finite values")
        metrics = _metrics(scenario, evidence, ())

    if evidence.operator_aborted is True or (
        _finite_number(evidence.stop_request_time_s) and 0 <= evidence.stop_request_time_s <= scenario.timeout_s
    ):
        return EvaluationResult(Outcome.ABORTED, metrics, "Operator aborted or requested a stop."
                                + (" " + "; ".join(issues) if issues else ""))
    if issues:
        return EvaluationResult(Outcome.INVALID, metrics, "; ".join(issues))

    failures: list[str] = []
    if evidence.collision_detected:
        failures.append("simulator reported a collision")
    if scenario.evaluation.require_route_completion and not evidence.route_completed:
        failures.append("route was not completed")

    if scenario.fault is not None:
        if metrics.time_to_stop_s is None:
            failures.append("vehicle did not reach the configured stopped condition")
        else:
            if metrics.time_to_stop_s > scenario.evaluation.max_time_to_stop_s:
                failures.append("time to stop exceeded the configured limit")
            if metrics.distance_after_fault_m is None:
                return EvaluationResult(
                    Outcome.INVALID,
                    metrics,
                    "Insufficient simulator observations to calculate post-fault distance.",
                )
            if metrics.distance_after_fault_m > scenario.evaluation.max_distance_after_fault_m:
                failures.append("distance after fault exceeded the configured limit")

    if failures:
        return EvaluationResult(Outcome.FAILED, metrics, "; ".join(failures))
    return EvaluationResult(Outcome.PASSED, metrics, "All applicable criteria were satisfied.")


def _evidence_issues(
    scenario: Scenario,
    evidence: RunEvidence,
    observations: Sequence[VehicleObservation],
) -> list[str]:
    issues: list[str] = []
    if type(evidence.operator_aborted) is not bool:
        issues.append("operator_aborted must be a boolean")
    request = evidence.stop_request_time_s
    if request is not None and (
        not _finite_number(request) or not 0 <= request <= scenario.timeout_s
    ):
        issues.append("stop request time must be finite and within the run")
    if evidence.stop_request_delivered is not None and type(evidence.stop_request_delivered) is not bool:
        issues.append("stop request delivery must be boolean or unavailable")
    if request is None and evidence.stop_request_delivered is not None:
        issues.append("stop request delivery has no request time")
    if not observations:
        issues.append("no simulator vehicle observations were recorded")
    else:
        if len(observations) < 2:
            issues.append("at least two simulator observations are required")
        previous_time: float | None = None
        for observation in observations:
            values = (observation.timestamp_s, observation.x_m, observation.y_m, observation.speed_mps)
            if any(not _finite_number(value) for value in values):
                issues.append("simulator observations contain non-finite values")
                break
            if not 0 <= observation.timestamp_s <= scenario.timeout_s:
                issues.append("simulator timestamps must be within the run timeout")
                break
            if observation.speed_mps < 0:
                issues.append("simulator observations contain negative speed")
                break
            if previous_time is not None and observation.timestamp_s <= previous_time:
                issues.append("simulator observation timestamps are not strictly increasing")
                break
            if (previous_time is not None
                    and observation.timestamp_s - previous_time > scenario.evaluation.max_observation_gap_s):
                issues.append("simulator observation gap exceeds the configured bound")
            previous_time = observation.timestamp_s

    if type(evidence.route_completed) is not bool:
        issues.append("route completion evidence is unavailable")
    if type(evidence.collision_detected) is not bool:
        issues.append("collision evidence is unavailable")

    if scenario.fault is not None:
        activation = evidence.actual_fault_activation_s
        if not _finite_number(activation):
            issues.append("actual fault activation time is unavailable")
        elif not 0 <= activation < scenario.timeout_s:
            issues.append("actual fault activation must be within the run timeout")
        elif observations and not issues:
            if not observations[0].timestamp_s <= activation <= observations[-1].timestamp_s:
                issues.append("simulator evidence does not cover actual fault activation")
            confirmed_stop = _time_to_confirmed_stop(scenario, observations, activation)
            stop_window_end = activation + scenario.evaluation.max_time_to_stop_s
            if confirmed_stop is None and observations[-1].timestamp_s < stop_window_end:
                issues.append("simulator evidence ends before the configured stop-evaluation window")
    elif evidence.actual_fault_activation_s is not None:
        issues.append("baseline evidence must not contain a fault activation")
    return issues


def _finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _metrics(
    scenario: Scenario,
    evidence: RunEvidence,
    observations: Sequence[VehicleObservation],
) -> RunMetrics:
    if scenario.fault is None or evidence.actual_fault_activation_s is None:
        return RunMetrics(
            time_to_stop_s=None,
            distance_after_fault_m=None,
            route_completed=evidence.route_completed if type(evidence.route_completed) is bool else None,
            collision_detected=evidence.collision_detected if type(evidence.collision_detected) is bool else None,
            stop_request_time_s=(evidence.stop_request_time_s
                                 if _finite_number(evidence.stop_request_time_s)
                                 and evidence.stop_request_time_s >= 0 else None),
            stop_request_delivered=(evidence.stop_request_delivered
                                    if type(evidence.stop_request_delivered) is bool else None),
        )

    activation = evidence.actual_fault_activation_s
    stop_time = _time_to_confirmed_stop(scenario, observations, activation)
    distance = _distance_after_time(observations, activation, stop_time)
    return RunMetrics(
        time_to_stop_s=None if stop_time is None else stop_time - activation,
        distance_after_fault_m=distance,
        route_completed=evidence.route_completed if type(evidence.route_completed) is bool else None,
        collision_detected=evidence.collision_detected if type(evidence.collision_detected) is bool else None,
        stop_request_time_s=(evidence.stop_request_time_s
                                 if _finite_number(evidence.stop_request_time_s)
                                 and evidence.stop_request_time_s >= 0 else None),
        stop_request_delivered=(evidence.stop_request_delivered
                                    if type(evidence.stop_request_delivered) is bool else None),
    )


def _time_to_confirmed_stop(
    scenario: Scenario,
    observations: Sequence[VehicleObservation],
    activation_time_s: float,
) -> float | None:
    criteria = scenario.evaluation
    stopped_since: float | None = None
    previous_time: float | None = None

    for observation in observations:
        if observation.timestamp_s < activation_time_s:
            continue
        if previous_time is not None and observation.timestamp_s - previous_time > criteria.max_observation_gap_s:
            stopped_since = None
        if observation.speed_mps <= criteria.stop_speed_threshold_mps:
            if stopped_since is None:
                stopped_since = observation.timestamp_s
            if observation.timestamp_s - stopped_since >= criteria.stopped_duration_s:
                return observation.timestamp_s
        else:
            stopped_since = None
        previous_time = observation.timestamp_s
    return None


def _distance_after_time(
    observations: Sequence[VehicleObservation],
    start_time_s: float,
    end_time_s: float | None,
) -> float | None:
    if len(observations) < 2:
        return None
    stop_time = math.inf if end_time_s is None else end_time_s
    distance = 0.0
    segment_found = False

    for previous, current in zip(observations, observations[1:]):
        segment_start = max(previous.timestamp_s, start_time_s)
        segment_end = min(current.timestamp_s, stop_time)
        if segment_end <= segment_start:
            continue
        segment_duration = current.timestamp_s - previous.timestamp_s
        if segment_duration <= 0:
            continue
        start_fraction = (segment_start - previous.timestamp_s) / segment_duration
        end_fraction = (segment_end - previous.timestamp_s) / segment_duration
        start_x = previous.x_m + (current.x_m - previous.x_m) * start_fraction
        start_y = previous.y_m + (current.y_m - previous.y_m) * start_fraction
        end_x = previous.x_m + (current.x_m - previous.x_m) * end_fraction
        end_y = previous.y_m + (current.y_m - previous.y_m) * end_fraction
        distance += math.hypot(end_x - start_x, end_y - start_y)
        segment_found = True

    return distance if segment_found else None
