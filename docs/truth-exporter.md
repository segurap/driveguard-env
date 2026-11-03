# Independent simulator truth exporter

**P1-05 DONE: producer contract and bounded qualification.** See
[P1-05 acceptance, evidence and limits](p1-05-acceptance.md).
The manual driving baseline and fault-run scoring remain unqualified.

## Final implementation

`scripts/unity/DriveGuardTruthExporter.cs` runs only in the separate truth-player
build. Normal baseline Configure removes its compile symbol. Final build:
`windows-truth-build-20261102T021330Z`; the original baseline player is unchanged.

The exporter publishes schema-1 JSON in `std_msgs/msg/String` on
`/driveguard/ground_truth` from `/AWSIM`, reliable/volatile/depth 10.
It reads the uniquely bound ego rigidbody's physics pose, point velocity and angular
velocity, not GNSS, localization or renderer-interpolated pose. Unity-to-ROS mapping
and scene MGRS origin define map coordinates. Quaternion is normalized.

The reported child remains `awsim_ego_body`. Source audit and live fixtures verify a
unique base_link marker at ROS body offset `(0,0,0.04)` m with identity relative
rotation. Runtime checks gate availability. Use a rotated position offset and
`omega cross offset` velocity correction; do not simply relabel the root pose.

The `ego-nonwheel-body-v1` collision policy combines initial/current supported-shape
penetration queries with latched body-impact callbacks. Wheel support, triggers,
own colliders and ignored pairs/layers are excluded. Unsupported geometry makes
coverage unknown. A brief collision remains recorded after separation. Missing or
unqualified observations never become a no-collision result.

Session UUID, epoch, sequence and simulation stamp identify generations. Backward
stamps and large discontinuities start an epoch; known retired sessions, regressing
epochs and reordered samples are rejected. Small unsignalled teleports are unsupported;
use a fresh player/session for run reset. A previously unseen UUID must be authorized
by the run controller. Dispatch is capped at 10 Hz, not guaranteed real time.

## Run and review

```powershell
.\.venv\Scripts\python.exe setup.py --only truth-build
.\.venv\Scripts\python.exe setup.py --only truth-qualification
.\.venv\Scripts\python.exe setup.py --only truth-capture
```

Qualification is explicitly opt-in and moves the actual simulated rigidbody into an
isolated fixture, tests motion/turns, teleport, labelled backward-stamp injection,
contact/clearance and stopped-goal dwell. It launches no Autoware engagement. Normal
capture does not enable fixture motion, geometry or stamp injection. Players stop
on exit; logs and progress are retained. Native UI rewind is not claimed.

Final qualification passed 17 checks on 236 frames; normal capture passed 30 frames.
Ruff, 11 protocol tests and 10 goal tests passed. Goal location for the actual driving
route still belongs to P1-06; fixture goal coordinates must not be used as a road goal.

## Source/configuration audits

- [Root-to-marker audit](../artifacts/phase1/truth-frame-audit-20261102T012829678497Z/review.json):
  actual unpacked build-scene hierarchy and 4 cm offset.
- [Installed calibration comparison](../artifacts/phase1/sensor-extrinsics-audit-20261102T013932755503Z/review.json):
  sensor-kit/GNSS positions match; kit rotation differs by 1.398e-5 rad, within the
  1e-4 rad source-comparison tolerance. IMU marker differs by 180 degrees; review
  publisher axis/gravity conventions during localization qualification before edits.
  No live Autoware TF sample is claimed.
- [Generation replay](../artifacts/phase1/truth-generation-review-20261102T012504391949Z/review.json):
  60 ordered frames accepted; 30 known retired-session frames rejected.

The early GNSS candidate had invalid zero quaternions and remains unsuitable as full
pose truth. Early exporter builds kept availability flags false; the final build
uses explicit supported-geometry and marker checks, exercised by the final suite.
Float32 source precision is not increased by JSON double serialization.
