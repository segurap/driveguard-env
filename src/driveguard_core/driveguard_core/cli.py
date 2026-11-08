"""Offline validation and evidence scoring commands; no ROS imports."""

import argparse
import json
from pathlib import Path
import sys

from .evaluator import Outcome, RunEvidence, VehicleObservation, evaluate_run
from .results import _reject_constant, _unique_object, build_result, load_result, save_result
from .scorecard import render_scorecard
from .comparison import compare_runs, render_comparison
from .artifacts import protect_output, verify_artifacts
from .comparison_review import read_review
from .comparison_review import review_pair
from .comparison_capture import prepare_review
from .scenario import load_scenario


EXIT_CODES = {Outcome.PASSED: 0, Outcome.FAILED: 1, Outcome.INVALID: 2, Outcome.ABORTED: 3}


def read_evidence(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    required = {"observations", "route_completed", "collision_detected"}
    optional = {"actual_fault_activation_s", "actual_fault_deactivation_s", "operator_aborted",
                "stop_request_time_s", "stop_request_delivered", "issues"}
    if not isinstance(data, dict) or required - data.keys() or data.keys() - required - optional:
        raise ValueError("evidence has missing or unknown fields")
    if not isinstance(data["observations"], list):
        raise ValueError("evidence.observations must be an array")
    observations = []
    for item in data["observations"]:
        if not isinstance(item, dict) or set(item) != {"timestamp_s", "x_m", "y_m", "speed_mps"}:
            raise ValueError("observation requires timestamp_s, x_m, y_m and speed_mps")
        observations.append(VehicleObservation(**item))
    issues = data.get("issues", [])
    if not isinstance(issues, list) or any(not isinstance(item, str) or not item.strip() for item in issues):
        raise ValueError("evidence.issues must be an array of nonempty strings")
    values = {key: value for key, value in data.items()
              if key not in {"observations", "actual_fault_deactivation_s", "issues"}}
    return RunEvidence(observations=observations, **values), data.get("actual_fault_deactivation_s"), issues


def main(argv=None):
    parser = argparse.ArgumentParser(prog="driveguard", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate-scenario")
    validate.add_argument("scenario", type=Path)
    score = commands.add_parser("evaluate")
    score.add_argument("scenario", type=Path)
    score.add_argument("evidence", type=Path)
    score.add_argument("--output", required=True, type=Path)
    score.add_argument("--run-id", required=True)
    score.add_argument("--software-identity", required=True)
    score.add_argument("--map-identity", required=True)
    score.add_argument("--clock-origin-s", required=True, type=float)
    report = commands.add_parser("report", help="Render a validated result as a Markdown scorecard")
    report.add_argument("result", type=Path)
    report.add_argument("--output", required=True, type=Path)
    compare = commands.add_parser("compare", help="Check recorded A/B comparability and export metrics")
    compare.add_argument("left", type=Path)
    compare.add_argument("right", type=Path)
    compare.add_argument("--output", required=True, type=Path)
    compare.add_argument("--format", choices=("markdown", "csv", "json"), default="markdown")
    compare.add_argument("--review", type=Path, help="Bound environment/configuration/clock review JSON")
    compare.add_argument("--verify-artifacts", action="store_true",
                         help="Verify manifest paths relative to each result directory")
    audit = commands.add_parser("verify-artifacts", help="Verify run artifact SHA-256 hashes")
    audit.add_argument("result", type=Path)
    audit.add_argument("--root", type=Path, help="Run directory; defaults to result parent")
    audit.add_argument("--output", required=True, type=Path)
    prepare = commands.add_parser("prepare-review", help="Assemble A/B review from verified collector snapshots")
    prepare.add_argument("left", type=Path)
    prepare.add_argument("right", type=Path)
    prepare.add_argument("--allowed-change", action="append", required=True)
    prepare.add_argument("--output", required=True, type=Path)
    live = commands.add_parser("run-baseline", help="Run the guarded Windows/WSL simulator baseline")
    live.add_argument("--repo-root", required=True, type=Path)
    live.add_argument("--profile", required=True, type=Path)
    live.add_argument("--scenario", required=True, type=Path)
    live.add_argument("--output-root", required=True, type=Path)
    live.add_argument("--repeat", type=int, choices=range(1, 6), default=1)
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare-review":
            for path in (args.left, args.right):
                protect_output(args.output, path, load_result(path), path.parent)
            review = prepare_review(args.left, args.right, args.allowed_change)
            checked = review_pair(load_result(args.left), load_result(args.right), review)
            args.output.write_text(json.dumps(review, indent=2, allow_nan=False) + "\n", encoding="utf-8")
            print(f"review {checked['status']}: {args.output}")
            return 0 if checked["status"] == "passed" else 2
        if args.command == "verify-artifacts":
            result = load_result(args.result)
            root = args.root or args.result.parent
            protect_output(args.output, args.result, result, root)
            audit = verify_artifacts(result, root)
            args.output.write_text(json.dumps(audit, indent=2, allow_nan=False) + "\n", encoding="utf-8")
            print(f"{audit['status']}: {audit['verified_count']} artifacts verified")
            return 0 if audit["status"] == "passed" else 1
        if args.command == "compare":
            if args.output.resolve() in (args.left.resolve(), args.right.resolve()):
                raise ValueError("comparison output must differ from input results")
            if args.review and args.output.resolve() == args.review.resolve():
                raise ValueError("comparison output cannot replace its review")
            left, right = load_result(args.left), load_result(args.right)
            for path, result in ((args.left, left), (args.right, right)):
                protect_output(args.output, path, result, path.parent)
            audits = [verify_artifacts(result, path.parent) for path, result in
                      ((args.left, left), (args.right, right))] if args.verify_artifacts or args.review else (None, None)
            comparison = compare_runs(left, right, *audits,
                                      review=read_review(args.review) if args.review else None)
            args.output.write_text(render_comparison(comparison, args.format), encoding="utf-8")
            print(f"comparable={comparison['comparable']}: {args.output}")
            return 0 if comparison["comparable"] else 2
        if args.command == "report":
            if args.output.resolve() == args.result.resolve():
                raise ValueError("report output must differ from input result")
            rendered = render_scorecard(load_result(args.result))
            args.output.write_text(rendered, encoding="utf-8")
            print(f"report: {args.output}")
            return 0
        if args.command == "run-baseline":
            from .baseline import run_baseline
            for _ in range(args.repeat):
                directory, result = run_baseline(args.repo_root, args.profile, args.scenario, args.output_root)
                print(f"{result['outcome']}: {directory / 'result.json'}", flush=True)
                code = EXIT_CODES[Outcome(result["outcome"])]
                if code:
                    return code
            return 0
        scenario = load_scenario(args.scenario)
        if args.command == "validate-scenario":
            print(f"valid: {scenario.scenario_id} (schema {scenario.schema_version})")
            return 0
        evidence, end, issues = read_evidence(args.evidence)
        evaluation = evaluate_run(scenario, evidence)
        result = build_result(run_id=args.run_id, scenario=scenario, evaluation=evaluation,
                              software_identity=args.software_identity, map_identity=args.map_identity,
                              clock_origin_s=args.clock_origin_s,
                              actual_activation_s=evidence.actual_fault_activation_s,
                              actual_deactivation_s=end, evidence_issues=issues)
        save_result(args.output, result)
        print(f"{result['outcome']}: {result['explanation']} ({args.output})")
        return EXIT_CODES[Outcome(result["outcome"])]
    except (ValueError, OSError, TypeError) as error:
        print(f"driveguard: {error}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
