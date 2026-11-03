# P1-05 independent truth acceptance

Status: **DONE for the independent producer contract and bounded qualification.** P1-04 remains DONE.
A full scored driving run remains unqualified until the P1-06 baseline and stream-health gates pass.

This task establishes the independent producer contract and bounded qualification
cases. It does not establish a healthy Autoware driving baseline or authorize
fault-run scoring. Those remain gated on the manual map/route baseline and stream
health requirements, including the unchanged 0.5-second observation-gap bound.

## Contract

- Source: pinned AWSIM `9e55528131a1df8de703d997518251491cb4adf6`, owned exporter
  source and managed-assembly hashes in the separate truth-player build manifest.
- Pose: ego rigidbody physics position/rotation, Unity-to-ROS conversion, scene MGRS
  origin; map metres and unit quaternion. Render interpolation is not a pose source.
- Frame: pose remains `awsim_ego_body`. Runtime verifies the unique base_link marker
  offset `(0,0,0.04)` m in ROS body axes and identity relative rotation. Convert using
  rotated offset and `omega cross offset` point-velocity correction.
- Velocity: physics point velocity at the root, expressed in body axes, m/s; angular
  velocity in body axes, rad/s. No GNSS or Autoware localization subscription.
- Collision policy `ego-nonwheel-body-v1`: supported non-trigger body colliders,
  excluding WheelCollider road support. Initial/current penetration greater than
  0.1 mm is queried with exact supported-shape penetration checks. Body collision
  callbacks latch impacts through separation. Own colliders, ignored layers/pairs
  and triggers are excluded. Unsupported geometry yields unknown coverage.
- Epoch: fresh player has a fresh session UUID; backward source timestamp or a
  discontinuity exceeding `max(5 m, 2*speed*elapsed + 0.5 m)` starts a new epoch.
  This heuristic does not claim detection of every sub-5-m teleport. Run resets must
  restart the player, or use a reset that triggers a generation boundary; arbitrary
  unsignalled small teleports are unsupported and invalidate a scoring run.
- Ordering: duplicate/reordered frames, known retired sessions and regressing epochs
  are rejected. UUIDs do not encode chronological order; consumers must authorize
  session transitions and reset accumulated metrics at a generation boundary.
- Timing: ROS simulation stamp plus physics fixed-time field; publication is capped
  at 10 Hz, not guaranteed real time. Missing/stale messages mean unknown evidence.
- Goal geometry v1: map-frame cylinder, heading tolerance, stopped point speed and
  continuous dwell. Defaults: radius 0.5 m, height tolerance 0.25 m, heading tolerance
  0.2 rad, stopped speed 0.1 m/s, dwell 2 s, maximum sample gap 0.5 s. Leaving,
  movement, a gap or generation change resets dwell. Unqualified mapping is unknown.

## Qualification scope and limitations

The explicit `truth-qualification` stage disables the demo control loop after
startup and lifts the actual ego rigidbody 100 m clear of road and NPCs. It exercises
stationary, straight, yaw-turn, 10 m teleport, labelled backward-stamp injection,
controlled initial overlap, separation and stopped-goal dwell. Temporary test
geometry exists only inside that player process. It does not test road handling,
braking, Autoware control, or a driven route.

Backward-stamp injection tests the live producer's reset branch; it is explicitly
labelled in every affected frame. It does not demonstrate native Unity UI rewind.
The supported run-reset procedure is a fresh player/session. The goal fixture is
fixed from its first stopped sample and tests geometry/dwell, not route planning.
P1-06 must select and freeze a real Shinjuku route/goal before a driving baseline;
the sample scenario's placeholder coordinates are not validated map coordinates.

Installed sensor-kit/GNSS extrinsic positions match scene markers; the small kit
rotation difference is within the declared source-comparison tolerance. IMU marker
orientation differs by 180 degrees and requires axis/gravity convention review
during localization qualification. This does not affect rigidbody-derived truth
and is not evidence that an IMU calibration edit is appropriate. No live Autoware
TF sample has been claimed.

## Commands

```powershell
.\.venv\Scripts\python.exe setup.py --only truth-build
.\.venv\Scripts\python.exe setup.py --only truth-qualification
.\.venv\Scripts\python.exe setup.py --only truth-capture
```

The qualification stage automatically reviews raw capture data; a missing case or
failed physics check makes the stage fail. Normal capture never enables the fixture
flag. All modes retain logs and evidence and stop their player on exit. The original
baseline player and Windows firewall remain unchanged.

## Retained development evidence

- First fixture: `windows-wsl-dds-20261102T014908017356Z`, failed motion/turn checks
  because AWSIM had parked the body with FreezeAll; all other observed cases retained.
- Corrected fixture: `windows-wsl-dds-20261102T015955735403Z`, passed all then-current
  checks, 5.6796875 m displacement, 0.003504692 m velocity-integral error,
  -0.893999626 rad yaw versus -0.894977344 rad integrated angular velocity.
- Final build: `windows-truth-build-20261102T021330Z`; Unity build succeeded.
- Final fixture: [qualification review](../artifacts/phase1/windows-wsl-dds-20261102T025504887692Z/qualification-review.json),
  **17/17 checks passed**, 236 frames. Displacement 5.9609375 m, speed-integral
  error 0.011242306 m; yaw -0.857999499 rad versus integrated -0.858398555 rad.
  Maximum receive gap 0.159906717 s. Runtime marker and supported-contact gates
  available throughout; impact latched after separation; goal dwell passed.
- Normal capture: `windows-wsl-dds-20261102T025713349043Z`, 30 frames passed,
  all labelled normal with zero injected time offset, marker/contact gates available,
  no body penetration or impact observed. Both final players stopped cleanly.
- [Check logs and source snapshots](../artifacts/phase1/p105-checks-20261102T021506492917Z/checks.json):
  Ruff, 11 protocol tests and 10 geometric goal tests passed.

The raw diagnostic runs retain `truth_qualified=false` and `scoring_ready=false`:
these are qualification fixtures/short captures, not completed driving/fault runs.
Per-frame availability gates are now checked and true for the supported final build;
that does not waive episode identity, goal/map selection or observation-health gates.
Earlier binaries are not silently promoted by later reviews.

## Completion record

[Completion manifest](../artifacts/phase1/p105-completion-20261102T025952513491Z/completion-manifest.json)
retains 26 source/evidence hashes and immutable source/document snapshots. All 213
managed assembly identities were checked against the final native build manifest.
The setup-progress regression tests also passed (2 tests) after rerunning outside
the sandbox's denied temporary-directory access. Total focused Python tests: 23.

Key implementation files: `scripts/unity/DriveGuardTruthExporter.cs`,
`scripts/probe_simulator_truth.py`, `scripts/truth_contract.py`, `scripts/truth_goal.py`,
`scripts/review_truth_qualification.py`, `scripts/check_windows_wsl_dds.py`,
`host/build-windows-truth.ps1`, and `setup.py`. Tracker, truth contracts, local/cloud
status and animated flow reflect the completed bounded qualification.
