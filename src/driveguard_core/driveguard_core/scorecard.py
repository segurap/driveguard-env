"""Human-readable views of validated results; never rescore evidence."""

from .results import validate_result


def _cell(value):
    if value is None:
        return "N/A"
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(
        ">", "&gt;").replace("|", "&#124;").replace("\r", " ").replace("\n", "<br>")


def render_scorecard(result):
    """Render deterministic Markdown, preserving verdict, units and missing data."""
    validate_result(result)
    rows = [("Run", result["run_id"]), ("Scenario", result["scenario"]["scenario_id"]),
            ("Outcome", result["outcome"]), ("Evidence quality", result["evidence_quality"]["status"]),
            ("Explanation", result["explanation"])]
    metrics = result["metrics"]
    rows += [("Route completed", metrics["route_completed"]),
             ("Collision detected", metrics["collision_detected"]),
             ("Time to stop (s)", metrics["time_to_stop_s"]),
             ("Distance after fault (m)", metrics["distance_after_fault_m"]),
             ("Stop request time (s)", metrics["stop_request_time_s"]),
             ("Stop request delivered", metrics["stop_request_delivered"])]
    rows += [("Clock domain", result["clock"]["domain"]),
             ("Clock origin (s)", result["clock"]["origin_s"])]
    rows += [(key.replace("_", " ").capitalize(), value) for key, value in result["provenance"].items()]
    fault = result["fault"]
    if fault:
        rows += [("Fault " + key.replace("_", " "), value) for key, value in fault.items()]
    lines = ["# DriveGuard run scorecard", "", "| Field | Recorded value |", "| --- | --- |"]
    lines += [f"| {_cell(key)} | {_cell(value)} |" for key, value in rows]
    lines += ["", "## Evidence issues", ""]
    lines += ([f"- {_cell(issue)}" for issue in result["evidence_quality"]["issues"]]
              or ["No issues recorded."])
    lines += ["", "## Artifact manifest", "", "| Recorded path | SHA-256 |", "| --- | --- |"]
    lines += [f"| {_cell(item['path'])} | {_cell(item['sha256'])} |" for item in result["artifacts"]]
    if not result["artifacts"]:
        lines += ["| No artifacts recorded | N/A |"]
    lines += ["", "This report preserves the recorded result; it does not verify artifact files or rescore truth.",
              "N/A means absent or inapplicable, never zero. Fixture reports are not live qualification.", ""]
    return "\n".join(lines)
