# P1-06 manual baseline

## Guarded baseline completed (2026-11-03)

Run `autoware-bridge-20261103T155142313217Z` passed the bounded P1-06 route
contract. Autoware initialized, accepted the frozen 13.37 m lanelet-255 route and
entered autonomous mode only after readiness held. DriveGuard published a
sender-scoped 2.0 m/s planning limit to one live planner subscriber while retaining
the independent 3.0 m/s hard-abort guard. Independent truth measured a 2.061 m/s
peak and 13.318 m displacement.

Autoware transitioned from autonomous to STOP on arrival. The controller treated
only that expected route-arrival transition as eligible for continued independent
verification; all other unexpected mode exits remain fatal. The frozen goal passed
after two continuous seconds inside the 0.5 m position, 0.25 m height, 0.2 rad yaw
and 0.1 m/s stop thresholds. Zero reordered truth samples were dropped. Final speed
was 0.0 m/s, the planning limit was cleared using the same sender identity, the
bridge stopped cleanly, and AWSIM process count returned to zero.

This closes P1-06 within the explicitly selected camera-excluded,
empty-road-perception baseline profile. It does not qualify the full
camera/traffic-light-recognition profile or live fault scoring. The next Phase 1
task is P1-07 relay/no-bypass verification.

## Emergency-brake fallback passed (2026-11-03)

Run `autoware-bridge-20261103T133224179278Z` deliberately exercised the emergency
fallback after a 3.002-second bounded engagement. Independent truth recorded a
0.686 m/s peak and 0.422 m displacement. The controller published 132 emergency
commands, observed STOP at 0.0 m/s for the required interval and cleared the latch.
The bridge matched one AWSIM emergency reader; its workers drained with zero
overflow, pending items, errors or live threads. AWSIM and all owned processes
stopped. This validates the fallback only; route completion remains open.

Goal evaluation now handles bounded DDS reordering without weakening the truth
contract: each reordered frame is discarded and resets goal dwell, while a fourth
consecutive reorder aborts. Stale sessions and epoch regressions remain fatal. The
focused truth, goal and controller suites pass; the next gate is a guarded route
retry using this logic and the validated emergency brake.

## Route-completion attempt rejected; brake fallback added (2026-11-03)

Run `autoware-bridge-20261103T131319923715Z` entered autonomous mode but aborted on
a reordered independent-truth sample about 3 m before the frozen goal. The AD API
STOP and disable-control requests both returned success, yet STOP was not confirmed
and the retained final truth speed was 2.470 m/s. The wrapper separately crashed
while writing a character unsupported by the Windows console encoding. AWSIM and
all session-owned processes were terminated; the complete container session was
copied into the run's host evidence directory. This is a rejected safety result,
not route completion.

The wrapper now sanitizes console text. The controller now publishes a reliable,
transient-local emergency command when a requested STOP has not reduced truth speed
below 0.1 m/s after two seconds. It retains that command while moving and clears it
only after STOP and near-zero truth speed remain independently observed for two
seconds. Focused lint, compilation and eight unit tests pass. The separate bounded
probe above subsequently validated the fallback.

## Abort-first controlled engagement passed (2026-11-02)

Run `autoware-bridge-20261103T033135878721Z` passed the bounded autonomous-mode
transition and mandatory STOP contract. Autonomous mode was observed for 3.015 s;
independent truth measured a maximum speed of 0.894 m/s and maximum displacement of
0.602 m, below the 2 m/s and 2 m abort thresholds. `change_to_autonomous` and
`change_to_stop` both returned success. STOP was confirmed with final speed 0.0 m/s,
so the disable-control fallback was not required. Available memory was 3.71 GiB at
the action and at least 3.08 GiB throughout; swap remained effectively unused. The
clock watchdog remained healthy, 1,857 truth messages were forwarded, active-window
TCP errors were zero and all bridge workers drained cleanly. AWSIM and all owned
processes stopped. As in the preceding passive run, the motion-planning container
exited `-11` during later scoped shutdown; this repeatable cleanup issue occurred
outside the successful control window. Route completion and the manual baseline are
still unproven.

[Controlled evidence](../artifacts/phase1/autoware-bridge-20261103T033135878721Z/controlled-engagement.json),
[run report](../artifacts/phase1/autoware-bridge-20261103T033135878721Z/report.json),
[startup/resources](../artifacts/phase1/autoware-bridge-20261103T033135878721Z/startup.json).

## Low-memory passive readiness passed (2026-11-02)

Run `autoware-bridge-20261103T032031010909Z` passed the route and passive engagement
readiness gates with the qualified truth player and empty-road perception profile.
Localization initialized, lanelet 255 was accepted, a fresh nonempty trajectory was
observed and autonomous mode became available. No mode change or engagement was
requested. The bridge forwarded 1,913 truth messages; the clock watchdog counted
7,887 messages without failure. Minimum WSL available memory was about 1.64 GiB,
final availability was 1.75 GiB and swap stayed effectively unused. All bounded
publication workers drained without overflow, pending work, error or live thread,
and AWSIM stopped. The motion-planning component container exited `-11` during the
later scoped shutdown while other nodes were terminating; no owned live process
remained. This post-window cleanup caveat is retained and does not prove driving.

[Run report](../artifacts/phase1/autoware-bridge-20261103T032031010909Z/report.json),
[route evidence](../artifacts/phase1/autoware-bridge-20261103T032031010909Z/route-acceptance.json),
[readiness evidence](../artifacts/phase1/autoware-bridge-20261103T032031010909Z/engagement-readiness.json),
[startup/resources](../artifacts/phase1/autoware-bridge-20261103T032031010909Z/startup.json).

## First low-memory passive run: invalid harness selection (2026-11-02)

Run `autoware-bridge-20261103T030850060656Z` failed before route acceptance and
without requesting autonomous mode. The wrapper selected the standard player rather
than the qualified truth-exporter player, yielding zero forwarded ground-truth
samples and leaving localization INITIALIZING. A second wiring defect kept traffic
light recognition enabled whenever command forwarding was enabled; its container
reached 2.53 GiB RSS and WSL available memory fell to 151 MiB. Both defects are fixed:
readiness/controlled stages select and require a truth-exporter manifest, and
recognition-off now has an independent launch flag. The run is retained as rejected
evidence, not a readiness result. `/clock` remained live and no bridge overflow,
write error, process death, route request or engagement occurred.

## Low-memory empty-road readiness profile prepared (2026-11-02)

An explicit, source-guarded launch overlay can now select Autoware's
`use_empty_dynamic_object_publisher`. This preserves the planner-facing empty-object
topic while omitting the heavy object-recognition group for an empty-road diagnostic.
It is opt-in and does not redefine the full baseline. Generated XML and the pinned
source hashes passed an in-container preparation check. The controlled probe also
requires at least 512 MiB of WSL `MemAvailable` before requesting autonomous mode and
continues enforcing that limit during its bounded observation. Runtime readiness and
memory reduction are not yet proven; the next action is a passive readiness run.

Status: ACTIVE. Localization, bounded camera cleanup and one guarded route-acceptance
request passed in the opt-in vector-map profile. The recognition-off,
readiness-delimited timing window and isolated vehicle-command consumption proof
also passed. Controlled engagement and the driven baseline remain open.

## Latest controlled attempt: blocked before engagement (2026-11-02)

Run `autoware-bridge-20261103T023720190910Z` did not reach the autonomous request.
The simulator publication stream stopped before route preconditions could remain
fresh, so the route request, mode change and engagement flags all remained false.
The controlled probe failed on its readiness deadline; no STOP request was necessary
because autonomous mode was never requested. Cleanup encountered a WSL service
timeout, but the harness stopped the player and no AWSIM process remained.

The bounded bridge itself reported zero worker overflow, errors and pending samples,
with maximum queue depth 3, and `Player.log` contained no TCP write-abandon marker.
This narrows the next investigation beyond the previously repaired synchronous
bridge callback: add explicit simulator/WSL liveness evidence and correlate Windows
GPU/platform events before another controlled retry.

[Controlled probe](../artifacts/phase1/autoware-bridge-20261103T023720190910Z/controlled-engagement.json),
[route guard](../artifacts/phase1/autoware-bridge-20261103T023720190910Z/route-acceptance.json),
[bridge evidence](../artifacts/phase1/autoware-bridge-20261103T023720190910Z/bridge.json),
and [stage report](../artifacts/phase1/autoware-bridge-20261103T023720190910Z/report.json)
retain the failed pre-engagement attempt.

The follow-up exact-window export
`platform-diagnostics-20261103T024745395454Z` retained the missing platform clue.
Windows event logs contained no selected GPU/display/resource warning or error. At
`02:43:09 UTC`, however, the WSL kernel logged an order-7 page-allocation failure
with about 112 MiB free and approximately 6.96 GiB anonymous memory resident; a
vsock accept timeout followed. This supports WSL memory pressure/fragmentation as
the current stall mechanism. It is not an OOM-kill and does not establish a Windows
GPU reset. Future loaded runs now include a five-second advancing-clock watchdog and
automatically invoke platform diagnostics after a controlled-stage failure.

## Latest result: passive engagement readiness passed (2026-11-02)

Run `autoware-bridge-20261103T022440488610Z` reached the guarded `ready` state after
INITIALIZED localization, route acceptance, a nonempty trajectory, autonomous-mode
availability, fresh truth/localization/trajectory and matched AWSIM readers for
control, gear, hazard and turn-indicator commands. It requested neither a mode change
nor engagement.

The TCP-to-local bridge now hands each route to an observable bounded publication
worker rather than blocking its single receive executor in the destination
`publish()` call. Fourteen workers accepted the complete run with **zero overflow,
zero errors, zero pending samples and zero live threads after shutdown**. The maximum
queue depth was **5** on raw IMU; both LiDAR routes peaked at **2**. The stage report
passed, the player was stopped by the harness and no AWSIM process remained.

[Readiness evidence](../artifacts/phase1/autoware-bridge-20261103T022440488610Z/engagement-readiness.json),
[bridge worker evidence](../artifacts/phase1/autoware-bridge-20261103T022440488610Z/bridge.json),
[route evidence](../artifacts/phase1/autoware-bridge-20261103T022440488610Z/route-acceptance.json),
and the [stage report](../artifacts/phase1/autoware-bridge-20261103T022440488610Z/report.json)
retain the pass and exact source hashes. This authorizes preparation of an abort-first
controlled-mode/engagement test; it does not itself prove engagement or driving.

## Latest result: passive engagement readiness rejected safely (2026-11-02)

Run `autoware-bridge-20261103T020837880236Z` reached 175-176 Autoware nodes,
INITIALIZED localization, accepted the guarded lanelet-255 route and produced a
nonempty planning trajectory. It did not request a mode change or engagement.

The readiness gate returned `not_ready`. Autonomous mode never became available;
at about **172.190 s simulation time**, `/clock`, independent ground truth,
localization and the trajectory stopped advancing and became stale. The Windows
`Player.log` records Cyclone DDS abandoning a write on a blocking TCP socket at the
same publication boundary. This is a failed passive readiness attempt, not an
engagement or driving failure: the vehicle was never commanded to engage or move.
The harness stopped the player and no AWSIM process remained.

[Readiness evidence](../artifacts/phase1/autoware-bridge-20261103T020837880236Z/engagement-readiness.json),
[route evidence](../artifacts/phase1/autoware-bridge-20261103T020837880236Z/route-acceptance.json),
[bridge counters](../artifacts/phase1/autoware-bridge-20261103T020837880236Z/bridge.json),
and the [stage report](../artifacts/phase1/autoware-bridge-20261103T020837880236Z/report.json)
retain the rejection, source hashes and cleanup result. Next, bound or isolate
TCP-to-local publication backpressure, then repeat this passive gate before adding
any abort-first controlled-engagement action.

## Latest result: command consumption passed without motion (2026-11-02)

Run `autoware-bridge-20261102T234850471674Z` requested only hazard lights from a
diagnostic publisher on domain 43. The bridge forwarded the messages to Windows TCP
domain 42 and AWSIM status followed **disabled → enabled → disabled**. The bridge
recorded **14** forwarded commands and **one matched destination reader**. Maximum
absolute velocity was **0.001679 m/s longitudinal** and **0.000673 m/s lateral**.
No throttle/brake/steering control, gear, emergency, route or engagement command was
published. The player was stopped by the check and no AWSIM process remained.

[Command/status evidence](../artifacts/phase1/autoware-bridge-20261102T234850471674Z/command-consumption.json),
[bridge evidence](../artifacts/phase1/autoware-bridge-20261102T234850471674Z/bridge.json),
and [stage report](../artifacts/phase1/autoware-bridge-20261102T234850471674Z/report.json)
retain the result and source hashes.

The preceding failed diagnostic forwarded 142 messages but had zero matched Windows
readers. Inspection showed that AWSIM subscribers and Autoware `vehicle_cmd_gate`
publishers both use reliable, TRANSIENT_LOCAL QoS, while the bridge had created
VOLATILE command endpoints. The bridge now uses TRANSIENT_LOCAL specifically for
simulator-bound command routes; sensor routes retain their previous QoS. This proves
command consumption and the QoS repair, not engagement or longitudinal control.

## Latest result: readiness timing passed (2026-11-02)

Run `autoware-bridge-20261102T233902528549Z` preserved full-startup measurements and
activated a separate timing window only after localization, all required streams and
three identical **161-node** graph snapshots were observed. The window lasted
**139.472054 s**, exceeding its 60-second minimum, and passed the unchanged
0.5-second bound:

| Stream | Samples | Maximum receive gap |
| --- | ---: | ---: |
| Raw IMU | 4,244 | 0.308329 s |
| Derived IMU | 4,242 | 0.307581 s |
| Derived vehicle twist | 2,120 | 0.282185 s |
| Localization kinematic state | 3,252 | 0.312043 s |

Every stream recorded zero header regressions and zero negative stamps; `/clock`
recorded zero regressions. [Raw startup and readiness-window evidence](../artifacts/phase1/autoware-bridge-20261102T233902528549Z/startup.json)
retains activation criteria, full-startup metrics and the explicit passed verdict.
The top-level window status says `measuring` because that run preceded the final
presentation-state fix; its completed duration and nested `verdict.status=passed`
are the acceptance fields. Later captures finalize the outer status as `complete`.

This bounded profile intentionally excluded the camera image, disabled traffic-light
recognition and disabled simulator-bound commands. No route or engagement was sent.
The process-death log lines were emitted during scoped SIGINT teardown after evidence
capture; `remaining_owned_pids` is empty. This is timing acceptance for the opt-in
profile, not full-camera driving acceptance or vehicle-command proof.

## Latest result: route accepted without engagement (2026-11-02)

Run `autoware-bridge-20261102T221209316556Z` waited until localization was
INITIALIZED, operation mode was STOP, routing was UNSET, truth/odometry/clock were
fresh and the ego was stationary at the candidate start. It then issued exactly one
`/api/routing/set_route_points` request. No initialization, mode-change or engagement
request was issued.

Autoware returned success, `/api/routing/state` reached SET and the published route
selected preferred lanelet **255**. The published goal was **0.031010 m** from the
candidate (a Z-only map adjustment within the 0.1 m bound) and its orientation error
was **4.22e-8 rad**. Goal modification was disabled and no intermediate waypoints
were added. [Frozen ten-check review and input hash](../artifacts/phase1/autoware-bridge-20261102T221209316556Z/accepted-route-review.json)
and [raw route evidence](../artifacts/phase1/autoware-bridge-20261102T221209316556Z/route-acceptance.json)
retain the response, installed message constants, request, published route and
independent readiness observations. Seven focused route guard/review tests passed.

This proves bounded route acceptance only. It does not prove command delivery to the
vehicle, sustained stream timing, engagement, motion, arrival or scoring readiness.
The run still observed long camera publish calls and earlier gyro-odometer timing
warnings remain unresolved; those are not waived by route acceptance.

## Timing A/B: camera payload is not the sole cause (2026-11-02)

### Recognition-off comparison: catastrophic stall removed, timing gate still open

Run `autoware-bridge-20261102T232344995493Z` kept the camera image excluded and
commands disabled, and also passed the official
`use_traffic_light_recognition:=false` launch argument through a source-hash-guarded
overlay. This isolates an unused traffic-light inference branch without modifying
the pinned underlay. The run reached **161 nodes**, produced **3,532** localization
samples and passed bounded startup. The log contains no traffic-light fine-detector
or TensorRT engine-build marker and no negative-time/process-death marker.

Across the complete startup observation, raw IMU maximum receive gap was
**0.492188 s** and localization was **0.344718 s**, both within 0.5 seconds. Derived
IMU reached **0.603096 s** and derived vehicle twist **0.663147 s**, so the unchanged
timing gate is still not met. All four observed streams had zero header regressions
and zero negative header stamps; `/clock` had zero regressions. The 7,276 uniquely
matched IMU callbacks had median bridge-to-observer delay **0.001116 s** and maximum
**0.311910 s**. This removes the earlier catastrophic multi-second stall but does
not turn startup into a scored driving pass.

[Startup and sensor evidence](../artifacts/phase1/autoware-bridge-20261102T232344995493Z/startup.json),
[callback comparison](../artifacts/phase1/autoware-bridge-20261102T232344995493Z/timestamp-analysis.json),
and [overlay record](../artifacts/phase1/autoware-bridge-20261102T232344995493Z/sensor-overlay.json)
retain the result. `bridge.json` records commands disabled and the image route
excluded. No route or engagement was requested; no owned live process remained.
The next run added the readiness-delimited window described above and passed it.

The separate `autoware-timing` profile explicitly excluded only
`/sensing/camera/traffic_light/image_raw` and disabled every simulator-bound command
route. It retained camera metadata, clock, LiDAR, GNSS, IMU, vehicle status, truth,
the normal Autoware stack and resource/timestamp observation. Its receive-only
launcher exception verifies both the bridge report and live process arguments; the
normal command-enabled launcher guard remains the default.

Run `autoware-bridge-20261102T224005720846Z` did **not** pass. Removing image payload
reduced matched raw-IMU bridge-to-observer callback delay from **2.062 s** in the
accepted-route run to **0.568 s**, but the passive observer still measured a
**1.459565 s** raw-IMU receive gap and **1.856136 s** derived-velocity gap. Both exceed
the unchanged 0.5 s scoring bound. During startup, raw-IMU age temporarily exceeded
11 s. Autoware later aborted `pose_instability_detector` with `cannot store a negative
time point in rclcpp::Time`; the stage was marked failed. This A/B therefore shows
camera transport contributes load but is not the sole timing failure.

[Failed timing evidence](../artifacts/phase1/autoware-bridge-20261102T224005720846Z/timestamp-analysis.json)
retains the callback comparison; `startup.json` and `autoware-stack.log` in the same
directory retain the gap and fatal exception. No route, command forwarding or
engagement was requested, and post-run checks found no AWSIM or owned Autoware
processes. Do not relax gyro tolerances or the 0.5 s gate based on this experiment.

## Latest result: camera cleanup passed (2026-11-02)

Run `autoware-bridge-20261102T214530214270Z` passed the bounded loaded startup and
cleanup stage with 175 observed nodes. Camera exit completed in **1.235349 s** versus
the unchanged **2 s** deadline, exit code 0, no forced termination. The player was
stopped by the check. No route or engagement request was sent.

The earlier trace separated ROS teardown from later interpreter finalization.
`camera_publish_worker.py` now explicitly closes its exit trace and requests owned
child exit only after successful publication-loop completion and ROS node/context
teardown. It intentionally bypasses remaining interpreter/spawn finalizers. The
child starts no queue feeder; OS exit closes its read handles, while the parent
retains pending-frame accounting and closes its queue. Failed/incomplete teardown
cannot take the success-exit path. This is an explicit clean process exit, not a
claim that arbitrary interpreter finalizers completed.

[Shutdown evidence and source hashes](../artifacts/phase1/autoware-bridge-20261102T214530214270Z/camera-shutdown-review.json)
retains the actual worker source matching the run input hash. Twelve worker
regressions passed, including failure guards and queue/forced-cleanup behavior.
All three CPU-only ROS cases passed: idle 0.078 s, tiny image 0.065 s and large image
0.065 s. These short results do not guarantee every future shutdown meets deadline.

Localization again reached INITIALIZED and matched independent truth within
**0.014722 m**, **0.000507 rad**, with **0.138307 s** stamp skew.
[Readiness review](../artifacts/phase1/autoware-bridge-20261102T214530214270Z/localization-readiness.json).
The stack launched slowly and reached the full graph during the observation
window; no claim is made that the initial few-node period was full load.

The run still recorded gyro-odometer IMU timeout warnings. A bounded startup/cleanup
pass is not a healthy driving baseline. Next validate the candidate route and
resolve/measure sensor timing before requesting engagement. Earlier failure records
below remain historical evidence and are not rewritten as passes.

## Earlier result: localization initialized (2026-11-01)

Run `autoware-bridge-20261102T034840912045Z` changed only GNSS height fitting to
`vector_map` through an isolated package-share overlay. Underlay files, NDT search
settings and the original simulator stayed unchanged. The native initializer
executable is linked from its underlay; the overlay does not replace that binary.
Default setup behavior is unchanged; this profile requires an explicit flag.

[Readiness review](../artifacts/phase1/autoware-bridge-20261102T034840912045Z/localization-readiness.json)
confirmed INITIALIZED (installed constant value 3), valid map-frame kinematic pose,
map/base_link connectivity and contemporaneous normal-mode truth:

- Position difference: **0.017242 m**.
- Orientation difference: **0.000812 rad**.
- Stamp skew: **0.192714 s**.
- Actual parameters: height fitting `vector_map`, NDT 200 particles, 100 startup
  trials, 150 m map radius and 2 m voxel resolution. NDT settings were not tuned.
- NDT input: 545 observed clouds on `/localization/util/downsample/pointcloud`;
  last sample 561 points in base_link with valid-sized 16-byte XYZ records.
- Twenty Monte Carlo progress messages and final scan-matching OK were observed.
  Early No InputSource failures were followed by successful automatic retries;
  the log records alignment success and EKF/NDT activation.

[Memory comparison](../artifacts/phase1/autoware-bridge-20261102T034840912045Z/heightfit-comparison.json):
initializer sampled peak RSS fell from 1998.7 MiB to 97.1 MiB. Sampled maximum swap
use fell from 2373.3 to 1354.5 MiB. These are independent runs, not a repeatability
study; low-memory pressure is reduced, not eliminated.

**Overall stage still FAILED:** camera worker natural exit 2.4094 s exceeds the
unchanged 2 s deadline; no forced termination. Localization success does not turn
that failed cleanup result into a pass. No DriveGuard initialization service call,
route or engagement request was sent; the stack's built-in initializer retried.

```powershell
.\.venv\Scripts\python.exe setup.py --only autoware-camera-raw `
    --build-manifest artifacts/phase1/windows-truth-build-20261102T021330Z/build-manifest.json `
    --startup-seconds 180 `
    --pointcloud-overlay /tmp/driveguard-pointcloud-build-20261101T200035Z/component-install `
    --tensorrt-overlay /tmp/driveguard-tensorrt-build-20261101T222235Z/install `
    --vector-map-heightfit
```

NDT/initializer/map source was retained in `ndt-source-inspection-20261102T033949726538Z`.
NDT registration uses MultiThreadedExecutor. Its map client and initializer have
synchronous waits, but the successful run does not support diagnosing a simple
single-threaded deadlock. Next: fix the camera exit deadline and validate the
candidate route using this recorded localization profile; do not engage yet.

## Earlier localization preflight

Run `autoware-bridge-20261102T031901270869Z` used the qualified truth player and
the recorded pointcloud/TensorRT overlays for 180 seconds. The stack observation
completed without matched fatal markers, but the overall stage **failed cleanup**:
camera worker natural exit was 2.6864 seconds versus the unchanged 2-second limit.
There was no forced termination. This is not a passed baseline or cleanup check.

[Passive readiness review](../artifacts/phase1/autoware-bridge-20261102T031901270869Z/localization-readiness.json):
localization API state **INITIALIZING** (state 2 according to installed message
constants), no valid kinematic pose, no observed map/base_link connection, and
autonomous mode unavailable. EKF repeatedly requested an initial pose. No
initialization service, route or engagement request was issued.

The IMU question is resolved at the frame-binding level:
the actual `ImuSensor` component is rotated Unity-X 180 degrees beneath the named
marker. Its effective ROS quaternion `(0,1,0,0)` agrees with both configuration and
[live TF](../artifacts/phase1/autoware-bridge-20261102T031901270869Z/imu-frame-review.json).
The earlier marker-only comparison omitted this child rotation. No marker-based
calibration edit is justified; dynamic sensor calibration is not claimed.

The observer now retains latest API/localization states, message constants,
transient-local TF, all observed TF edges and independent truth for the next run.
Readiness requires state/pose/TF plus contemporaneous truth agreement (1 m position,
0.2 rad rotation and 0.5 s stamp-skew limits). These are explicit initialization
readiness limits, not a waiver of scoring criteria. The current capture did not
retain simultaneous truth in this dedicated observer; early bridge truth delivery
alone does not replace that comparison. Five readiness tests and Ruff passed.

Initializer logs show EKF/NDT deactivation succeeded and then `Call align server`;
no alignment completion was recorded before shutdown. This is an in-progress NDT
alignment diagnosis, not proof that no initialization was attempted.

This earlier alignment diagnosis is superseded by the successful vector-map run
above; the cleanup failure remains unresolved. Retain cleanup failure as a separate gate.
Do not engage solely because startup ran.

## Candidate route

The installed Shinjuku lanelet map was copied read-only from the container into
`artifacts/phase1/p106-map-preparation/lanelet2_map.osm`. SHA-256:
`a064a60cc6d866ff2cfec8d3100886b5e7fd5fa83019b2729d9413809c62d39e`.

`scripts/prepare_baseline_route.py` uses the final P1-05 normal capture, rotates the
verified base_link offset, then searches road lanelets with matching position and
heading. It interpolates the left/right boundaries into an approximate centerline.
It sends no ROS commands and refuses to invent coordinates if no candidate exists.

| Item | Candidate |
| --- | --- |
| Lanelet ID | 255 |
| Start map x/y/z, m | 81377.343384 / 49916.890503 / 41.274003 |
| Start yaw, rad | 0.589340 |
| Goal map x/y/z, m | 81388.461500 / 49924.314203 / 41.372563 |
| Goal yaw, rad | 0.589444 |
| Forward distance on approximate centerline | 13.368758 m |
| Start lateral distance / heading error | 0.010814 m / 0.000226 rad |

[Candidate with input hashes](../artifacts/phase1/p106-map-preparation/route-candidate.json).
Autoware subsequently accepted this lanelet/goal in the guarded run above. Height uses map
elevation plus the captured start's road-relative base height, which requires live
verification; the accepted route adjusted goal Z by 0.031010 m and retained the
requested orientation. The sample scenario remains illustrative.

```powershell
.\.venv\Scripts\python.exe scripts/prepare_baseline_route.py `
    --map artifacts/phase1/p106-map-preparation/lanelet2_map.osm `
    --truth-run artifacts/phase1/windows-wsl-dds-20261102T025713349043Z
```

## Truth integration

Added read-only `/driveguard/ground_truth` forwarding from TCP domain 42 to local
UDP domain 43. The bridge check now automatically requires independent truth payloads
in both receiver processes when an experimental truth-player manifest is selected.
Managed assembly identities are verified before launching that player.

`autoware-bridge-20261102T031104546744Z` passed: both receivers received ten valid
normal-mode truth frames with no errors. Publisher `driveguard_bridge_local` offered
reliable/volatile/depth-10 QoS. Clock/LiDAR and reverse canary checks also passed.
Autoware, vehicle commands, routing and engagement were disabled. This is a bounded
delivery check, not sustained timing or driving qualification.

```powershell
.\.venv\Scripts\python.exe scripts/check_autoware_bridge.py `
    --build-manifest artifacts/phase1/windows-truth-build-20261102T021330Z/build-manifest.json `
    --seconds 45
```

## Remaining sequence

1. Launch the previously qualified resource overlays with this explicit truth-player
   manifest; do not silently select the older baseline binary without the exporter.
2. Capture effective TF/extrinsics and localization state. Use the verified actual IMU component binding rather than the marker-only
   comparison; live TF already matches that component.
3. Initialize using the verified live base pose, inspect initialization response and
   pose convergence. Pinned API is `/api/localization/initialize`, type
   `autoware_adapi_v1_msgs/srv/InitializeLocalization`; its captured request takes a
   bounded sequence of `PoseWithCovarianceStamped`. Populate from live state and
   explicit covariance; do not treat an API return alone as localization success.
4. **Done:** Autoware accepted one guarded lanelet-255 route; the response, SET state,
   published goal/lane sequence and input hash are frozen. No engagement was requested.
5. **Done in the scoped profile:** vehicle-command consumption, guarded route
   completion, independent pose/goal evidence, resource capture and cleanup passed.
   Earlier full-profile timing limitations remain recorded and are not waived.
6. **Done:** the actual bounded route completed and its retained evidence was reviewed.
