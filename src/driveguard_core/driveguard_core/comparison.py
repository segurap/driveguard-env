"""Fail-closed comparison of two recorded runs; no live A/B qualification claim."""

import copy
import csv
import math
import json
from io import StringIO

from .results import validate_result
from .scorecard import _cell
from .comparison_review import review_pair


def compare_runs(left, right, artifact_audit_a=None, artifact_audit_b=None, review=None):
    """Allow only named configuration changes; independent clock origins may differ."""
    for result in (left, right):
        validate_result(result)
    reasons = []
    review_result = review_pair(left, right, review) if review is not None else dict(status="not performed")
    if review_result["status"] == "failed":
        reasons.extend(review_result["reasons"])
    audits = (artifact_audit_a, artifact_audit_b)
    if review is not None and any(audit is None for audit in audits):
        reasons.append("reviewed comparison requires artifact verification for both runs")
    if any(audit is not None for audit in audits):
        for side, result, audit in zip(("A", "B"), (left, right), audits):
            if (audit is None or audit.get("run_id") != result["run_id"]
                    or audit.get("status") != "passed" or audit.get("verified") != result["artifacts"]):
                reasons.append(f"{side}: artifact verification failed or does not match manifest")
    if left["run_id"] == right["run_id"]:
        reasons.append("run IDs must differ")
    for side, result in (("A", left), ("B", right)):
        if result["outcome"] not in ("passed", "failed") or result["evidence_quality"]["status"] != "complete":
            reasons.append(f"{side}: complete scored evidence required")
        if not result["artifacts"]:
            reasons.append(f"{side}: artifact manifest required")
    if left["scenario"]["autoware_configuration"] == right["scenario"]["autoware_configuration"]:
        reasons.append("A/B configuration names must differ")
    if left["provenance"]["configuration_identity"] == right["provenance"]["configuration_identity"]:
        reasons.append("A/B configuration identities must differ")
    snapshots = []
    for result in (left, right):
        snapshot = copy.deepcopy(result["scenario"])
        for key in ("autoware_configuration", "configuration_identity"):
            snapshot.pop(key)
        snapshots.append(snapshot)
    if snapshots[0] != snapshots[1]:
        reasons.append("scenario/seed/route/fault schedule/evaluation criteria must match")
    for key in ("software_identity", "map_identity"):
        if left["provenance"][key] != right["provenance"][key]:
            normalized = review_result.get("runtime_code_identities", {})
            reviewed_runtime = (key == "software_identity" and review_result["status"] == "passed"
                                and normalized.get("a") is not None and normalized.get("a") == normalized.get("b"))
            if not reviewed_runtime:
                reasons.append(f"{key} must match")
    for key in ("domain", "run_start"):
        if left["clock"][key] != right["clock"][key]:
            reasons.append(f"clock {key} must match")
    comparable = not reasons
    metrics = []
    for key, unit in (("time_to_stop_s", "s"), ("distance_after_fault_m", "m"),
                      ("route_completed", "boolean"), ("collision_detected", "boolean")):
        a, b = left["metrics"][key], right["metrics"][key]
        delta = b - a if comparable and type(a) in (float, int) and type(b) in (float, int) else None
        # Input validation rejects non-finite metrics, but subtraction can overflow.
        if delta is not None and not math.isfinite(delta):
            reasons.append(f"{key}: delta overflow")
        metrics.append(dict(metric=key, unit=unit, a=a, b=b, delta_b_minus_a=delta))
    if reasons:
        for metric in metrics:
            metric["delta_b_minus_a"] = None
    return dict(schema_version=1, comparable=not reasons, reasons=reasons,
                run_a=left["run_id"], run_b=right["run_id"],
                configuration_a=left["scenario"]["autoware_configuration"],
                configuration_b=right["scenario"]["autoware_configuration"],
                outcome_a=left["outcome"], outcome_b=right["outcome"], metrics=metrics,
                artifact_verification="performed" if any(audit is not None for audit in audits) else "not performed",
                review=review_result)


def render_comparison(comparison, format="markdown"):
    if format == "json":
        return json.dumps(comparison, indent=2, allow_nan=False) + "\n"
    if format == "csv":
        output = StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["comparable", "reasons", "run_a", "run_b", "configuration_a", "configuration_b",
                         "outcome_a", "outcome_b", "artifact_verification", "review_status", "review_sha256",
                         "metric", "unit", "a", "b",
                         "delta_b_minus_a"])
        for metric in comparison["metrics"]:
            values = [comparison["comparable"], "; ".join(comparison["reasons"]),
                             *[comparison[key] for key in ("run_a", "run_b", "configuration_a",
                                                          "configuration_b", "outcome_a", "outcome_b")],
                      comparison["artifact_verification"],
                      comparison["review"]["status"], comparison["review"].get("review_sha256", "N/A"),
                      *["N/A" if value is None else value for value in metric.values()]]
            writer.writerow(["'" + value if isinstance(value, str) and value.lstrip().startswith(
                ("=", "+", "-", "@")) else value for value in values])
        return output.getvalue()
    lines = ["# DriveGuard recorded-run comparison", "",
             f"Comparable: {comparison['comparable']}", "",
             f"Artifact verification: {comparison['artifact_verification']}", "",
             f"Environment/configuration/clock review: {comparison['review']['status']}", "",
             f"Review identity: {comparison['review'].get('review_sha256', 'N/A')}", "",
             f"A: {_cell(comparison['run_a'])} / {_cell(comparison['configuration_a'])} / {comparison['outcome_a']}",
             f"B: {_cell(comparison['run_b'])} / {_cell(comparison['configuration_b'])} / {comparison['outcome_b']}", ""]
    lines += [f"- {_cell(reason)}" for reason in comparison["reasons"]]
    lines += ["", "| Metric | Unit | A | B | B minus A |", "| --- | --- | --- | --- | --- |"]
    lines += ["| " + " | ".join(_cell(value) for value in metric.values()) + " |"
              for metric in comparison["metrics"]]
    lines += ["", "Metadata comparability only: environment hardware, clock epochs and declared",
              "configuration content differences require separate review. This is not live A/B qualification.",
              "N/A is absent/inapplicable; differences are suppressed for non-comparable inputs.", ""]
    return "\n".join(lines)
