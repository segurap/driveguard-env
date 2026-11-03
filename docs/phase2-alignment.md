# Phase 2 Requirements Alignment

This document maps the Phase 2 report (`DriveGuard_progress_report.pdf`) to the current
repository. It is a planning/status record, not a claim that the listed features exist.

## Current Status

The repository implements the reproducible Autoware/AWSIM environment: pinned versions,
Docker build and install scripts, host prerequisite checks, launch scripts, and two patches
for the pinned Autoware commits. The new `driveguard_core` package contains stack-neutral
scenario YAML parsing/validation, a baseline scenario example, and pure evidence-based scoring.
The parser and evaluator have unit tests. ROS 2 orchestration, live simulator/stack interfaces,
fault relay nodes, result persistence/reporting, and CI are not implemented. The environment
has not been validated as a complete run on this workspace's Windows/WSL host.

## Required MVP Components

| Component | Report responsibilities | Repository status |
| --- | --- | --- |
| Scenario contract | Load and validate YAML scenario settings, evaluation thresholds, and fault schedules | Implemented in `driveguard_core`; execution not implemented |
| Scenario runner | Run baseline/fault tests; manage readiness, lifecycle, timeout, abort, and cleanup | Not implemented |
| Stack adapter | Isolate Autoware-specific AD API commands and observations; support two selected Autoware configurations | Not implemented |
| Fault injector | Intercept sensor streams without modifying AWSIM or Autoware; implement LiDAR dropout, GNSS loss, and message delay; record actual activation/deactivation | Fault types and schedules are defined; live relay not implemented |
| Evidence monitor and evaluator | Record AWSIM-derived vehicle state and diagnostics; calculate stop time, distance after fault, collision state, and route completion; classify outcomes | Pure evaluator implemented; ROS 2 evidence collection not implemented |
| Results and scorecard | Store schema-valid JSON per run with versions, settings, timestamps, metrics, artifacts, verdict, and explanation; compare equivalent configurations; display/export reports | Not implemented |
| Quality and CI | Unit, integration, launch, lint, and static-analysis checks; GPU-backed AWSIM smoke test; PR and scheduled workflows | Not implemented |

## Functional Requirement Coverage

Requirements are partially implemented as follows:

| IDs | Required capability |
| --- | --- |
| FR-01, FR-02 | Scenario shape, required fields, types, and ranges validated in `driveguard_core`; no scenario registry/CLI |
| FR-03 to FR-10 | Configuration orchestration, readiness, live execution, injection/removal, evidence subscription, termination, and abort transport not implemented |
| FR-11 | Pure evaluator calculates stop time, post-fault distance, route/collision outcomes, and passed/failed/aborted/invalid; simulator evidence transport not implemented |
| FR-12 | Result schema, persistence, artifact indexing, and version capture not implemented |
| FR-13 to FR-14 | Cross-configuration comparability, scorecard view, and report export not implemented |

## Architectural Constraints

- Keep scenario, fault, evaluation, and report logic independent of Autoware internals. Isolate
  stack-specific topic/message mappings and AD API behavior in an adapter or configuration.
- Inject faults between AWSIM and the autonomy stack; do not modify either upstream system.
- Derive primary scorecard metrics from simulator-observed ground truth. Record Autoware
  diagnostics and MRM state only as supplemental evidence.
- Do not command a vehicle stop in response to an injected fault. Measure Autoware's response;
  operator abort is a separate intervention and must not count as autonomous success.
- Pin/version software, map, models, scenario, fault parameters, random seed, and run metadata.
- Keep core parsing, scheduling, scoring, and serialization unit-testable without launching the
  simulator. Use C++ for point-cloud relay only if profiling shows Python misses timing needs.

## MVP Acceptance Targets

- Demonstrate 1-2 Shinjuku routes end to end, including localization, routing, engagement,
  fault scheduling, evidence collection, verdict, and report, without manual coordination of
  internal steps.
- Support LiDAR dropout, GNSS loss, and added message delay against the pinned reference
  environment.
- Compare the same scenarios and faults across two selected Autoware configurations; flag
  mismatches that make results incomparable.
- For five runs with identical versions, configuration, scenario, fault settings, and random
  seed, retain the same verdict; target continuous-metric variance of 5% or less.
- Target fault injection timing error of 100 ms or less and report requested and actual fault
  times, detection/response timing when observable, and metric units.
- Emit a schema-valid JSON result for every completed run. Missing required evidence or fields
  must result in an invalid run, never a pass.
- On timeout or node failure, preserve evidence, deactivate faults, isolate the failed run, and
  allow a subsequent run without rebuilding the environment.
- Run unit/integration/lint/static checks on PRs; run the AWSIM smoke scenario on a
  self-hosted GPU runner on main or a scheduled workflow.
- Document setup, scenario execution, report interpretation, and recovery so another team
  member can operate the workflow.

The report's reference profile is Ubuntu with an NVIDIA GPU of at least 8 GB VRAM, at least
16 GB system RAM, and about 60 GB free disk. AWSIM/Autoware integration and GPU CI remain
unverified until run on suitable hardware.

## Suggested Implementation Order

1. Define a versioned JSON result schema and add serialization/validation tests.
2. Add ROS 2 evidence subscriptions and a configuration-isolated Autoware adapter; prove a
   baseline route before adding fault injection.
3. Add the three scheduled sensor faults and unconditional fault cleanup; measure actual
   injection timing and relay latency.
4. Add run lifecycle, timeout, abort, artifact capture, and single-command reporting.
5. Add two-configuration comparison, repeatability runs, and GPU-backed CI qualification.

## Explicitly Out of Scope for the MVP

Second independently developed autonomy stack, real-vehicle/HIL validation, regulatory
certification, customer tenancy/RBAC, production availability, large-scale distributed execution,
and formal simulator-to-real-world correlation.