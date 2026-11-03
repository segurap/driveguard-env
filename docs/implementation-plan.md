# DriveGuard MVP Implementation Plan

## Purpose and Scope

This plan turns the Phase 2 report into an implementation sequence for the semester MVP. The
goal is a repeatable ROS 2 test bench demonstrated with AWSIM and two precisely identified
Autoware configurations. A run should configure a route, optionally inject one scheduled
sensor-stream fault, gather simulator-ground-truth evidence, independently score the vehicle
response, and save a comparable report.

This is a plan, not a claim that the remaining components are implemented. No additional
runtime features are proposed in this document-only step.

## Current Status

For active task status, phase gates, and the work-session log, use
[project-tracker.md](project-tracker.md). The table below records the earlier planning
snapshot; the tracker records current verification, including unavailable test dependencies.

| Area | Status now | Evidence / limitation |
| --- | --- | --- |
| Reference environment | Scaffolded | Docker, pinned Autoware/AWSIM/map/model versions, host checks, launch scripts, and two pinned Autoware patches exist. A complete run has not been validated on this Windows/WSL workstation. |
| Scenario contract | Implemented | `driveguard_core` parses and validates scenario YAML, fault parameters, and evaluation criteria. |
| Evaluator | Implemented as pure logic | Scores injected-fault evidence for stop time, post-fault distance, route completion, collision, and four outcomes. It has no ROS data source yet. |
| Sample scenario | Present | `shinjuku_baseline.yaml` is a contract/example only; its start and goal have not been verified against the map. |
| Unit tests | Passing | 22 scenario/evaluator tests pass in the selected local Python environment. |
| ROS 2 nodes and launch | Not started | No runner, adapter, monitor, or fault-relay node exists. |
| Run JSON, scorecard, comparison | Not started | No result schema, persistence layer, report command, or comparator exists. |
| CI | Not started | No project workflow or self-hosted GPU runner has been qualified. |

The two report files in the repository are user-provided and remain untouched.

## Target Architecture

```mermaid
flowchart LR
    Operator[Operator or CI command] --> Runner[Scenario runner]
    Runner --> Scenario[Validated YAML scenario]
    Runner --> Adapter[Autoware adapter]
    Adapter -->|AD API: initialize, route, engage| Autoware[Autoware configuration]
    AWSIM[AWSIM] -->|sensor streams| FaultRelay[Fault relay]
    FaultRelay -->|forward, drop, or delay| Autoware
    AWSIM -->|vehicle pose, speed, collision, route state| Monitor[Evidence monitor]
    Autoware -->|diagnostics and MRM state, supplemental| Monitor
    Runner -->|fault schedule and lifecycle| FaultRelay
    Runner --> Monitor
    Monitor --> Evidence[Timestamped run evidence]
    Evidence --> Evaluator[Stack-neutral evaluator]
    Scenario --> Evaluator
    Evaluator --> Result[Schema-validated JSON result]
    Result --> Report[Scorecard and comparison report]
```

The simulator-to-autonomy path must be verified before choosing concrete topic remaps. Faults
belong in the relay between AWSIM and Autoware, without modifying either upstream system.
Autoware diagnostics may explain a result but must not determine the primary verdict.

## Components and Responsibilities

| Component | Owns | Does not own | Primary tests |
| --- | --- | --- | --- |
| Scenario contract (`driveguard_core`) | YAML schema, typed model, ranges, fault schedule validation | ROS entities, Autoware-specific topic names, execution | Parser tests, boundary and malformed-input tests |
| Scenario runner | Run state machine, readiness checks, run ID, timeout, completion, abort orchestration, guaranteed fault cleanup | Sensor transformation, scoring implementation, Autoware internals | State-transition tests, timeout/abort integration tests |
| Stack adapter | Configuration-specific Autoware AD API commands and readiness signals; maps stable DriveGuard intents to supported stack interfaces | Scenario policy, fault logic, primary scoring | Adapter contract tests, ROS integration tests against each supported configuration |
| Fault relay | Forward configured sensor topics, apply scheduled LiDAR dropout/GNSS loss/message delay, record actual onset/end | Driving commands, vehicle stop decisions, outcome verdict | Deterministic schedule tests, pass-through tests, activation/cleanup and latency tests |
| Evidence monitor | Simulator pose, speed, collision, route completion, timestamps; supplemental diagnostics/MRM observations | Verdict policy or commanding a fault response | Message-to-evidence mapping tests, clock and missing-field tests |
| Evaluator (`driveguard_core`) | Metrics and passed/failed/aborted/invalid classification from ground truth plus criteria | ROS subscriptions, stack-specific diagnostics as primary criteria | Pure unit tests, boundary tests, repeatability tests |
| Result store and report | JSON schema, atomic per-run persistence, artifact references, human-readable scorecard and comparison | Live ROS orchestration | Schema validation, serialization round-trip, report golden tests |
| CI and qualification | PR checks, scheduled GPU smoke/fault matrix, artifacts and test evidence | Replacing a local test with an unverified cloud run | Workflow validation and successful self-hosted GPU execution |

### Run State Model

Recommended states: `created -> validating -> checking_readiness -> starting -> running ->
finalizing -> completed`. Failure paths transition to `invalid`; operator intervention transitions
to `aborting -> finalizing -> aborted`. A run may only be `passed` or `failed` after the
evaluator has sufficient valid evidence. Finalization must always deactivate an active relay
fault, preserve available logs/evidence, and write a result or an explicit result-write error.

An operator abort is an intervention, not a successful autonomous response. Record the abort
request, stop-command delivery and vehicle observation separately; never turn this path into a
fault-test pass.

## Data Contracts

### Scenario YAML

The current contract already covers scenario ID, configuration ID, start and destination pose,
timeout, stop thresholds, continuous stopped duration, maximum observation gap, fault type,
target interface, activation time, duration, and message-delay amount. Before ROS integration:

- Version the scenario format (`schema_version`) so later changes can be migrated deliberately.
- Define whether timestamps are simulation time or monotonic wall time. Use one clock domain
  for fault timing and response metrics, and record its identity in every run.
- Define baseline behavior explicitly: no fault means fault metrics are not applicable, not zero.
- Bind pose and route fields to the actual AWSIM Shinjuku map coordinate frame; verify sample
  start/goal before treating the example as executable.
- Validate fault target interfaces against an allowlist from the adapter configuration so a
  typo cannot silently create a no-op test.

### Evidence and Result JSON

Define a versioned JSON result contract before building persistence. Minimum fields:

- `schema_version`, unique `run_id`, scenario ID and scenario hash.
- DriveGuard commit, environment/image identity, Autoware configuration ID and source pin,
  AWSIM/map/model versions, random seed, and relevant launch/configuration hashes.
- Requested and actual fault activation/deactivation times, fault type, target, and parameters.
- Evidence artifact paths/identifiers and data-quality indicators.
- Metrics with units: time to stop in seconds, post-fault distance in metres, route completion,
  collision, and optional diagnostic/MRM timing clearly marked supplemental.
- Outcome enum, human-readable explanation, and evaluator version.
- Stop-request fields only for operator abort, separate from the autonomous response metrics.

Missing required evidence must produce `invalid`, never an optimistic pass. Write result files
atomically so an interrupted process cannot leave a partial JSON document that appears valid.

## Implementation Milestones and Gates

### M0: Decisions and Interfaces

Resolve these before ROS topic-level implementation:

1. Name the two Autoware configurations and state exactly what differs between them. The report
   requires two configurations but does not define them; do not invent the comparison variable.
2. Inspect the pinned AWSIM/Autoware run to confirm topic names, types, QoS, frames, simulator
   clock source, route-completion signal, and collision signal.
3. Confirm how the adapter will request localization initialization, route setting, operation
   mode, and engagement through the supported AD API for both configurations.
4. Confirm target Ubuntu/GPU host and team GPU CI machine. Current Windows/WSL hardware does
   not meet the project's stated profile, and no AWSIM end-to-end behavior has been observed.
5. Approve scenario and result schema versions, clock semantics, and first calibrated acceptance
   thresholds with the team.

**Gate:** reviewed interface map and one reproducible manual baseline route on the pinned
environment. No fault injector work should start until the sensor forwarding path is known.

### M1: Contracts and Pure Core

Complete the current core package: scenario schema version, a versioned result schema and
serializer, stronger evaluator boundary tests, comparison-condition model, lint/test command,
and package installation checks. Keep core logic runnable without ROS or AWSIM.

**Gate:** all core tests pass; sample and fault scenarios validate; malformed evidence is
invalid; repeated identical evidence produces identical JSON and verdict.

### M2: Baseline ROS Execution

Implement the runner state machine, ROS lifecycle wiring, readiness checks, and Autoware adapter.
Run one baseline route first. Collect simulator state and stack diagnostics separately. Do not
add sensor faults until route setup and normal termination are reliable.

**Gate:** one documented command runs the baseline route from setup through JSON result, with
no manual internal launch/localization/route/engage steps and no injected fault.

### M3: Fault Relay

Implement one fault type at a time behind the confirmed topic/QoS remaps. Preserve message type
and required headers where relevant. Record actual first affected message and end time, not just
the timer callback time. Guarantee restoration in `finally`/shutdown paths.

Recommended order: GNSS loss (simple suppression), message delay (bounded queue and overflow
policy), then LiDAR dropout (large-message throughput/latency risk). Measure baseline and fault
relay latency; move the point-cloud path to C++ only if Python misses the approved timing target.

**Gate:** each fault demonstrably changes the data reaching Autoware, can be removed, meets the
provisional 100 ms activation timing target, and leaves the next run unaffected.

### M4: Scoring, Abort, and Run Artifacts

Connect the ROS evidence monitor to the pure evaluator, implement operator abort and watchdog
termination, capture required rosbag/log evidence, and persist schema-valid results. Calibrate
the stop-speed threshold, continuous duration, distance/time limits, and evidence windows from
actual simulator runs.

**Gate:** test pass, test failure, invalid/missing evidence, timeout, and operator abort produce
the correct distinct outcomes and complete artifacts. Abort cannot satisfy autonomous criteria.

### M5: Comparison and Qualification

Implement comparison only after the two configurations and condition-equivalence rules are
approved. Flag differences in scenario, seed, fault schedule, criteria, software pins, or missing
evidence. Add scorecard export and repeatability suite.

**Gate:** five identical runs retain verdict and meet the provisional 5% continuous-metric
variance target, or document and approve replacement baseline thresholds. Produce side-by-side
results for both configurations.

### M6: CI, Release, and Handoff

Run fast unit/lint/static checks on every PR. Use a self-hosted GPU runner for a pinned AWSIM
smoke test on main or scheduled runs; archive logs, JSON, and test summaries. Pin runner image,
scenario bundle, and artifact versions. Document setup, one-command execution, report meaning,
and recovery. Release qualification remains separate from ordinary PR unit tests.

**Gate:** another team member follows documentation on a second supported machine and can
reproduce a run; CI evidence is retained and tied to exact software/configuration versions.

## Priority and Dependency Summary

| Priority | Work | Depends on |
| --- | --- | --- |
| P0 | Identify both configurations; verify AWSIM topics/QoS/clocks and hardware host | Access to supported Ubuntu/GPU environment and team decisions |
| P1 | Version scenario/result contracts; strengthen pure-core tests | Existing `driveguard_core` |
| P2 | Baseline ROS runner, evidence monitor, and Autoware adapter | P0 interface map, P1 contracts |
| P3 | GNSS loss, message delay, LiDAR dropout relay | P2 stable pass-through and actual topic wiring |
| P4 | Abort/watchdog/finalization, artifact capture, result storage | P2/P3 lifecycle and evidence signals |
| P5 | Two-configuration comparison, repeatability, report export, GPU CI | P0 variant choice and P4 complete result artifacts |

The critical path is **hardware/interface access -> manual baseline -> automated baseline ->
fault relay -> validated scoring -> comparison -> GPU CI**. Pure schema/evaluator work can
proceed in parallel, but it cannot establish simulator integration success by itself.

## Risks and Mitigations

| Risk | Why it matters | Mitigation / decision gate |
| --- | --- | --- |
| Simulator topic or clock assumptions are wrong | Relay can silently drop, duplicate, or mistime data | Inspect actual graph and messages on pinned AWSIM before coding remaps; record QoS and time source |
| GPU runner cannot host the graphical simulator | No integration testing despite passing unit CI | Qualify U-M/course or team GPU host early; verify AWSIM support and Docker policy before relying on HPC |
| Variant comparison is undefined | Results may compare unlike conditions or no meaningful change | Team selects two concrete configs and documents the single intended variable before M0 gate |
| Sensor relay adds latency | Can alter the behavior being measured | Measure pass-through baseline; set latency budget; implement LiDAR in C++ only if evidence shows Python is inadequate |
| Evaluator receives sparse or inconsistent ground truth | False pass/fail or invalid metric | Explicit clock, maximum sample gap, evidence validity flags, and fail-closed invalid classification |
| Stop criteria encode wrong semantics | “Stopped” could be a transient near-zero sample | Use speed threshold plus continuous duration and max observation gap; calibrate using simulator traces |
| Abort path contaminates autonomy score | Operator intervention could look like successful fault handling | Keep abort outcome and stop command separate from autonomous metrics in API and result schema |
| Environment setup is expensive and unverified locally | Delays feedback and risks integration churn | Keep most behavior testable offline; reserve GPU environment for short integration gates and scheduled CI |

## Out of Scope

Second independently developed autonomy stack, real-vehicle/HIL validation, regulatory
certification, customer tenancy/RBAC, production availability, large-scale distributed execution,
and formal simulator-to-real-world correlation remain out of scope for this MVP.
