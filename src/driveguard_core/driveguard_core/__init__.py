"""Stack-neutral DriveGuard core contracts."""

from .evaluator import EvaluationResult, Outcome, RunEvidence, RunMetrics, VehicleObservation, evaluate_run
from .scenario import EvaluationCriteria, FaultDefinition, FaultType, Pose, Scenario, load_scenario, scenario_from_mapping
from .results import build_result, load_result, save_result, serialize_result, validate_result

__all__ = [
    "EvaluationCriteria",
    "EvaluationResult",
    "FaultDefinition",
    "FaultType",
    "Outcome",
    "Pose",
    "RunEvidence",
    "RunMetrics",
    "Scenario",
    "VehicleObservation",
    "evaluate_run",
    "load_scenario",
    "scenario_from_mapping",
    "build_result",
    "load_result",
    "save_result",
    "serialize_result",
    "validate_result",
]
