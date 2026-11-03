# DriveGuard execution tracker

Project views: [complete scope and flow](project-scope.html),
[live HTML planner](project-planner.html), and [Markdown planner](project-planner.md).
They are regenerated from the status tables in this file by
`scripts/update_project_planner.py`.

Last reviewed: 2026-11-03 (America/New_York).

## Current recap and next steps (2026-11-03)

**P1-07 DONE: live pass-through relay proof and no-bypass verification passed.** Run
`autoware-bridge-20261103T185014830363Z` (camera-excluded, empty-road-perception profile)
executed the new `relay-passthrough` stage: the bridge published the five frozen sensor
targets to `/driveguard/relay/...` names and `driveguard_sensor_relay` republished them
byte-identically on the original topics. All targets crossed the relay —
**2,035/2,036 LiDAR clouds, 204 GNSS poses each, 6,116 IMU samples** — and the relay
stopped with zero overflow, pending items, errors or live threads. The 64-topic endpoint
capture passed the `relayed` no-bypass check with **zero failures** (`p107-no-bypass.json`):
the bridge publishes no original sensor topic, relay inputs have exactly the bridge as
publisher and the relay as consumer, and every required Autoware subscriber was present.
Worst-case enqueue-to-publish relay time was **0.108 s** (PointCloud2 under load), 0.035 s
GNSS and 0.088 s IMU; a pass-through latency budget still needs explicit agreement before
Phase 4 (D-05). The inventory is frozen in `config/dds/relay-inventory.json`; offline
verification on the retained P1-06 capture passes `direct` and fails `relayed` with five
bypass findings (`p107-direct-baseline-20261103.json`). Ruff, 15 relay tests and the full
offline suite pass. This closes P1-07 in the documented profile; it does not qualify any
fault behavior, the full camera/recognition profile, or a latency acceptance.

**P1-06 DONE: guarded baseline route completed and evidence reviewed.** Run
`autoware-bridge-20261103T155142313217Z` initialized localization, accepted the
frozen 13.37 m lanelet-255 route, applied a sender-scoped **2.0 m/s** planning cap,
entered autonomous mode and satisfied the independent-truth goal contract. Peak
truth speed was **2.061 m/s**, displacement was **13.318 m**, and the goal passed
after the required two-second stopped dwell with zero reordered samples. Autoware's
normal arrival transition to STOP was observed; final truth speed was **0.0 m/s**.
The cap had one planner subscriber and was cleared after STOP. Available memory was
1.80 GiB, the bridge stopped cleanly, AWSIM count returned to zero, and the complete
evidence directory is retained. This closes the bounded P1-06 baseline in the
documented camera-excluded, empty-road-perception profile; it does not qualify live
fault scoring or the full camera/recognition profile. **Next: P1-07 relay/no-bypass
proof.**

**P1-06 emergency-brake validation PASSED.** Run
`autoware-bridge-20261103T133224179278Z` exercised the new emergency path during a
bounded 3.002 s autonomous observation. Peak independent-truth speed was
**0.686 m/s** and displacement was **0.422 m**. The controller published 132
emergency commands, confirmed STOP with final truth speed **0.0 m/s**, then cleared
the emergency latch. Available memory was 1.71 GiB at the retained result. The
bridge matched one AWSIM emergency-command reader, every recorded worker drained
with zero overflow/pending/error and no live thread, AWSIM stopped, and no
session-owned process remains. This qualifies the brake fallback; it does not
retroactively accept the rejected route attempt. Goal tracking now discards one to
three reordered frames, resets stopped-goal dwell for each, records the count and
aborts on a fourth consecutive reorder; stale sessions and epoch regressions remain
fatal. Ruff, 11 truth-contract tests, 12 goal tests, five controller tests and
compilation pass. The next runtime gate is a fresh guarded route-completion attempt.

**P1-06 route-completion attempt REJECTED; no process remains.** Run
`autoware-bridge-20261103T131319923715Z` entered autonomous mode but did not satisfy
the independent-truth goal contract. A reordered truth sample correctly activated
the abort path roughly 3 m before the goal. Both AD API STOP and disable-control
services returned success, but STOP was not independently confirmed and the last
truth speed was **2.470 m/s**. The setup supervisor also failed while printing an
unencodable replacement character to the Windows console. AWSIM and every
session-owned process were then terminated, and the container session was copied
to the host evidence directory. This attempt is not a route-completion pass.

The console writer now replaces characters unsupported by the active console
encoding. The controller now escalates a moving STOP to the transient-local
`/control/command/emergency_cmd` after two seconds, continues publishing while
truth speed exceeds 0.1 m/s, and clears the emergency latch only after STOP plus
two seconds of independently observed near-zero speed. Ruff, three setup-progress
tests, five controlled-engagement tests and Python compilation pass. The separate
bounded validation above subsequently qualified this emergency fallback.

**P1-06 abort-first controlled engagement PASSED.** Run
`autoware-bridge-20261103T033135878721Z` accepted the bounded route, successfully
changed to autonomous mode for **3.015 s**, and then successfully changed to STOP.
Peak independent-truth speed was **0.894 m/s** and maximum displacement was
**0.602 m**, within the 2 m/s and 2 m abort limits. STOP was confirmed for the
required interval with final speed **0.0 m/s**; disable-control fallback was not
needed. Available memory was 3.71 GiB at the control action and never fell below
**3.08 GiB**; swap remained effectively unused. The clock watchdog did not fail,
1,857 truth messages crossed the bridge, active-window TCP errors were zero, and
all bounded workers stopped with zero overflow, pending items, errors or live
threads. AWSIM and all owned processes stopped. The motion-planning container again
reported exit `-11` during later scoped shutdown, confirming a repeatable cleanup
caveat outside the successful control window. This proves only the short guarded
transition/STOP contract; completing the 13.37 m route and the manual baseline remain
open.

**P1-06 low-memory passive readiness PASSED; no mode change or engagement.** Run
`autoware-bridge-20261103T032031010909Z` used the qualified truth player, forwarded
1,913 ground-truth samples, initialized localization, accepted the bounded lanelet-255
route, produced a fresh nonempty trajectory and reached autonomous-mode availability.
Both route and readiness evidence explicitly record `engage_requested=false`; the
readiness probe also records `mode_change_requested=false`. The `/clock` watchdog
observed 7,887 messages without failure. Minimum WSL `MemAvailable` was approximately
**1.64 GiB**, final availability was 1.75 GiB and swap remained effectively unused,
compared with 151 MiB available in the rejected wiring run. The bridge stopped with
zero worker overflow, pending items, worker errors or live worker threads; AWSIM is
stopped. During scoped Autoware shutdown, after the evidence window, the motion
planning component container reported exit `-11` while the other nodes were
terminating; no owned live PID remained. Retain this as a cleanup caveat before the
abort-first controlled test, not as an in-window readiness failure.

**Low-memory passive attempt failed safely; two harness defects identified and
fixed.** Run `autoware-bridge-20261103T030850060656Z` used the ordinary 2026-10-31
player, so the bridge received **0** `/driveguard/ground_truth` samples. Localization
remained INITIALIZING, no route was requested, readiness remained unavailable and no
mode/engagement request was sent. The setup wrapper now requires and selects the
qualified truth-exporter build for both readiness and controlled stages; the bridge
also rejects an incompatible manifest before launching anything. The run additionally
showed that recognition-off was accidentally tied to receive-only mode: its traffic
light container grew to **2.53 GiB RSS** while WSL `MemAvailable` fell to **151 MiB**.
Recognition-off now has its own launch environment switch. `/clock` remained live,
the bridge stopped without overflow/errors, and no process died. Repeat the same
passive command before considering controlled engagement.

**Next passive profile prepared; runtime validation pending.** The pinned launch
overlay now has an explicit `--empty-road-perception` option for P1-06 readiness and
controlled stages. It selects Autoware's own empty dynamic-object publisher, so the
planner retains its required object stream while the heavy object-recognition group
is not launched. The ordinary baseline is unchanged. Overlay source hashes, XML
parsing, Ruff and Python compilation passed. Controlled engagement also now refuses
to request autonomous mode below **512 MiB MemAvailable** and treats crossing that
threshold during its three-second observation as an abort. The next run is passive
`engagement-readiness` with this profile; only a clean readiness/resource result may
advance to another controlled attempt.

**P1-06 controlled-engagement attempt BLOCKED before engagement.**
Run `autoware-bridge-20261103T023720190910Z` never requested the route, autonomous
mode or engagement. The Windows publication stream stopped before the guarded route
preconditions could remain fresh; route and controlled probes expired with stale
clock/truth/localization. Cleanup also observed a WSL service timeout. The bounded
bridge workers remained healthy (**zero overflow/errors/pending**, maximum queue
depth **3**), `Player.log` recorded no TCP write-abandon line, the harness stopped
AWSIM and no process remains. This does not invalidate the preceding passive
readiness pass, but controlled engagement is still unvalidated. Next, add an explicit
simulator/WSL liveness watchdog and collect Windows GPU/platform evidence around this
stall before retrying the autonomous request. That watchdog and automatic failure
capture are now implemented.

**Exact-window platform diagnosis:** capture
`platform-diagnostics-20261103T024745395454Z` found no selected Windows
System/Application GPU, display or resource warning/error. WSL did record a kernel
**page allocation failure (order 7)** at `02:43:09 UTC`, with about **112 MiB free**
and roughly **6.96 GiB anonymous memory** resident, followed by a vsock accept timeout.
The run used the configured 7.5 GiB WSL memory ceiling. This is evidence of WSL
memory pressure/fragmentation during the stall, not a full OOM-kill and not proof of
a GPU reset. Before another controlled retry, reduce the loaded Autoware profile or
carefully raise WSL memory based on host capacity, then rerun passive readiness with
the new five-second `/clock` watchdog.

**P1-06 latest: passive engagement-readiness gate PASSED; no engagement sent.**
Run `autoware-bridge-20261103T022440488610Z` reached 174 nodes, INITIALIZED
localization, accepted the bounded lanelet-255 route, produced a nonempty trajectory
and held autonomous-mode availability with fresh truth/localization/trajectory and
all required AWSIM command readers. The bridge now separates each TCP-to-local route
from the receive executor with an observable bounded publication worker. All **14**
workers drained, with **zero overflow, zero errors, zero pending items and zero live
threads**; maximum observed queue depth was **5**. No mode change or engagement was
requested. The harness stopped AWSIM and no process remained. The preceding failed
run remains retained: it exposed a blocking TCP publication stall at 172.190 s.
Next, implement an abort-first, tightly bounded controlled-mode/engagement test with
STOP fallback; manual driving remains unvalidated.

**P1-06 latest (2026-11-02): vehicle-command consumption PASSED without motion.**
Run `autoware-bridge-20261102T234850471674Z` proved the complete Linux UDP 43 →
bridge → Windows TCP 42 → AWSIM command path using only hazard lights. AWSIM status
followed **disabled → enabled → disabled**, the bridge forwarded 14 commands and
reported one matched Windows reader. Maximum observed velocity remained
**0.001679 m/s longitudinal** and **0.000673 m/s lateral**. No control, gear,
emergency, route or engagement command was available to the probe; AWSIM stopped
afterward. The first attempt exposed a real QoS defect: bridge command publishers
were VOLATILE while both pinned Autoware and AWSIM command endpoints require
TRANSIENT_LOCAL. The bridge now preserves the required durability on command routes.

**P1-06 timing result (2026-11-02): readiness-delimited timing PASSED; no engagement.**
Run `autoware-bridge-20261102T233902528549Z` retained full-startup diagnostics and
started a separate scoring window only after localization, required streams and three
unchanged 161-node graph snapshots were present. The **139.472 s** window passed the
unchanged 0.5-second limit: raw IMU **0.308329 s**, derived IMU **0.307581 s**,
vehicle twist **0.282185 s**, localization **0.312043 s**. All four streams had zero
header regressions and negative stamps; `/clock` had zero regressions. The camera
image and traffic-light recognition were excluded for this bounded timing profile,
and command forwarding, route and engagement were disabled. No live owned process
remained after scoped shutdown. This proves the opt-in timing profile, not driving or
the full camera/recognition configuration.

**P1-06 route result (2026-11-02): bounded route acceptance PASSED; engagement disabled.**
Run `autoware-bridge-20261102T221209316556Z` waited for initialized localization,
stopped operation mode, an unset route and fresh truth/odometry/clock, then sent
exactly one `set_route_points` request. Autoware returned success, routing reached
SET and published lanelet 255 with the expected goal orientation; goal position
error was 0.031010 m. No engagement request was sent. Seven focused route tests and
the ten-check offline evidence review passed. Gyro-odometer timing warnings,
engagement and the driving baseline remain unvalidated; command consumption was
subsequently proven by the hazard-light-only check above.
[Evidence and remaining work](p1-06-baseline.md).

**P1-04 and P1-05 are DONE within their recorded acceptance scopes.**
[P1-05 acceptance and retained evidence](p1-05-acceptance.md) covers the independent
physics-state producer, root-to-base_link mapping, body contacts, generation guards
and geometric stopped-goal contract. Final build `windows-truth-build-20261102T021330Z`
passed 17 live fixture checks (236 frames) and a separate 30-frame normal capture.
Ruff, 11 protocol tests and 10 goal tests passed. Both players stopped cleanly.

The original player and firewall are unchanged. The diagnostic captures are not
scored driving runs. The unchanged 0.5-second bound still must be met by all required
streams during a baseline; P1-04 recorded gaps on other streams remain unresolved.

**P1-06 DONE:** Autoware completed the bounded 13.37 m lanelet-255 route while
independent truth delivery and localization were verified in the opt-in profile.
The first camera-off A/B exposed a traffic-light fine-detector TensorRT build and one
negative-time crash. A repeat did not reproduce the negative stamp, but the builder
coincided with long stream loss. The source-guarded recognition-off comparison above
removed that builder and catastrophic stall. The subsequent readiness-delimited
window and isolated hazard command-consumption proof passed. The first passive
engagement-readiness attempt rejected advancement after a TCP publication stall;
bounded publication workers removed that synchronous receive-path pressure and the
clean readiness rerun and abort-first controlled engagement passed. The guarded
baseline then passed with independent goal dwell, mandatory STOP and scoped velocity
limit cleanup. All owned live processes stopped; retained zombies are recorded
separately and no AWSIM process remained.
Sample scenario and airborne fixture coordinates are not road-route coordinates.
P1-07 and the overall Phase 1 completion gate remain open.

This recap supersedes the chronological setup snapshots below.

Animated architecture view: open [flow.html](flow.html) in a browser. Play/pause, speed and
verified/planned views illustrate message flow; this is not a live telemetry connection.

| Area | Verified state |
| --- | --- |
| Phase 0 | 22 tests, Ruff and installed-wheel check passed on the recorded Windows environment |
| Linux environment | Pinned image built; GPU/DDS/X preflight passed |
| WSL graphics | Hardware OpenGL works with explicit WSLg forwarding; AWSIM binary lacks that backend. Both experimental Vulkan paths still failed after WSL update |
| Windows simulator | Win64 URP player built with Unity 6000.6.7f1; map imported and material-load gate passed |
| Unity | Installed 6000.6.7f1; license entitlement resolution confirmed in the Editor log |
| Editor migration | Build scripts target user-selected 6000.6.7f1; AWSIM source remains pinned, package and API migration recorded |
| Windows startup | 60-second check passed: RTX 4050 / Direct3D 12, RGL 0.18.0, standalone ROS 2 Humble with Cyclone DDS; player stopped after check |
| Windows/WSL data | Localhost TCP DDS test passed: advancing clock and 3 nonempty LiDAR samples received inside container; 26 topics / 13 services discovered; firewall unchanged |
| Sustained delivery | Saved 120-second report reviewed: 10601 clock / 1113 LiDAR samples; liveness criteria passed; firewall unchanged |
| Autoware transport | User-run TCP 42 <-> UDP 43 bridge check passed with two independent receiver processes and reverse canary |
| Autoware startup | Integrated run passed: 175 total / 171 new nodes; natural camera-worker exit 1.8911 s; no live owned stack processes remained; driving unqualified |
| Sensor correction | Decoder omission retained preprocessing; 1223 nonempty filtered clouds passed layout validation; remaining timing limits recorded |
| TensorRT memory experiment | Standalone peak RSS reduced to about 0.46 GiB; image equivalence, missing/truncated-cache rebuilds and incompatible-profile rejection passed; explicit overlay used in integrated capture |
| Runtime interface contract | P1-04 DONE: 61 topic contracts, 27 API schemas, 21 nested types, 12 live simulation-time responses; exact deployed inputs archived |
| Independent truth | P1-05 DONE: 17 live fixture checks, 30-frame normal capture, frame/contact/reset/goal contracts; driving qualification remains P1-06 |
| Live testing | P1-06 guarded 13.37 m route baseline passed with independent goal dwell and STOP; live fault scoring and the full camera/recognition profile remain unqualified |

**Windows build evidence:** build `windows-build-20261031T201114Z` passed ImportMap, Configure
and Build (Unity exit 0; BuildReport Success). The executable is
`artifacts/windows-player/20261031T201114Z/AWSIM.exe`. The
[build manifest](../artifacts/phase1/windows-build-20261031T201114Z/build-manifest.json)
records hashes; the full tracked migration diff, actual helper, package manifests and logs
are retained beside it. The package-manifest/build-manifest filename collision is fixed.

Fixed blockers: RGL IDs now use full `EntityId` keys/fields/constructors without integer
conversion; the Mono backend enum is `Mono2x`; map import uses its own CLI invocation,
and both later stages reject missing/unloadable map assets. The earlier inline import
reported success with absent assets; that attempt was intentionally stopped and retained.

The [60-second startup report](../artifacts/phase1/windows-runtime-20261031T202909Z/runtime.json)
passed with domain 42, localhost only and explicit `rmw_cyclonedds_cpp`. GPU, RGL and
ROS startup markers were observed, with no matched fatal log exception or early exit.
Both startup-test players have been stopped. No build or simulator is left running by this work.
This verifies bounded startup, not cross-host DDS, live sensor delivery, resource-sharing
correctness under all scenarios, driving performance or an Autoware baseline.

**Latest DDS result:** `windows-wsl-dds-20261031T212537381265Z` passed via localhost TCP,
domain 42: 161 clock messages with advancing simulation time, 3 nonempty LiDAR clouds
(last: 27075 points, 649800 bytes, frame `velodyne_top`). The graph exposed 26 topics and
13 services; publisher QoS and sample metadata are in
[topics.json](../artifacts/phase1/windows-wsl-dds-20261031T212537381265Z/topics.json).
The user explicitly declined firewall changes; none were applied. UDP attempts failed,
and inspection found AWSIM-specific Windows block rules plus WSL Hyper-V inbound blocking.
TCP uses existing WSL localhost forwarding instead. A native-library probe also established
that the bundled Windows DDS accepts `C:/...` configuration paths but rejects `file:///C:/...`.
The integration helper now handles WSL path conversion/direct execution, bounded receivers,
failure cleanup, live receive counts and actual sample-based acceptance.

**Next:** integrate a persistent Autoware transport/session, qualify resources and command
delivery, then perform the manual baseline. The earlier TCP receiver proof does
not validate the existing UDP Autoware launch; shared fixed listen ports would conflict.
P1-02 remains ACTIVE and P1-04 is ACTIVE (partial simulator interface evidence);
P1-06 and P1-07 remain open; P1-05 bounded producer acceptance is complete. The test player and receiver stopped after capture.
Repeat the bounded check with `python setup.py --only dds`; watch using `python setup.py --watch`.
See the [Windows runbook](windows-awsim.md).

**Bounded Autoware startup prepared (not executed):** `setup.py --only autoware-startup`
now keeps a command-enabled bridge and Windows player alive while observing a headless
Autoware launch for 180 seconds (configurable 30..300). It first repeats the two-receiver
transport gate, then records new nodes/services, fresh clock/LiDAR, GPU/memory snapshots,
startup errors, route forward counts and matched destination readers. A supervisor tracks
launched process identities and performs scoped shutdown. No route, localization-initialize
or engage request is issued. A structural startup pass is not ML/driving readiness or
Windows command acknowledgement. New Python/shell/runtime validation must be run by the
user in VS Code PowerShell; no agent terminal commands were run. Firewall policy is unchanged.
The [animated flow](flow.html) marks this as prepared/pending execution.

**Superseding startup result: FAILED (user-run, saved reports reviewed).** Capture
`autoware-bridge-20261101T053547640273Z` reached 164 nodes while receiving 5035 clock
and 1133 LiDAR samples in the startup observer. A Nebula Velodyne component rejected
the broadcast host IP (invalid sensor configuration). The pinned AWSIM lidar launch has
`launch_driver` default true; its parent does not override it. Inspection of the exact
pinned include chain confirms that disabling that flag alone still constructs a decoder;
it controls hardware acquisition rather than component creation. Simply changing
the host IP would mask an unwanted driver path. Later the shared `pointcloud_container`
exited with SIGKILL (-9). WSL's last snapshot had only 39652 kB MemAvailable and zero
free swap (about 7.49 GiB RAM / 2 GiB swap), strongly suggesting memory pressure;
the saved cgroup counters remained zero, so kernel OOM evidence is required for confirmation.
GPU used/free at that snapshot was 4879/1046 MiB, not proof of VRAM exhaustion.
Cleanup recorded no remaining live owned PIDs and six zombies. Startup is not qualified.

The monitor now detects the earlier `Failed to load node` / component-constructor errors.
**Diagnostic follow-up reviewed:** the user ran Ruff successfully and collected
`autoware-diagnostics-20261101T054834180462Z`. Its one command error was an absent
optional `tier4_sensing_launch/config` directory. Exported launch files were unresolved
Linux install symlinks, so the collector now dereferences them inside the container before
exporting regular files. The current kernel log begins at a new WSL boot at 01:48,
after the failed startup; zero OOM matches therefore does not clear the earlier failure.
The updated collector also requests any retained previous-boot kernel journal.

**Prepared, not yet executed:** `scripts/prepare_simulator_overlay.py` verifies the two
source Git blob hashes at the pinned launcher commit, copies sensor shares into a private
session prefix, removes exactly the Nebula decoder, preserves four preprocessing
components, and explicitly disables the hardware monitor. Original installed packages are
unchanged. Diagnostics prepares this candidate without activating it; future startup
sessions prepare and activate their own overlay using `AMENT_PREFIX_PATH` after sourcing
Autoware. Neither the corrected sensor pipeline nor memory qualification has passed yet.

**Latest diagnostic result reviewed:** Ruff passed and
`autoware-diagnostics-20261101T060050918955Z` completed with no command errors. Both pinned
source hashes matched; the isolated overlay prepared successfully, omitting one decoder and
retaining four preprocessing components with the hardware monitor disabled. Exported launch
previews are regular files. This establishes preparation/syntax, not runtime correctness.
The current and previous-boot journals contain no OOM matches, but neither covers the failure:
the failed startup belongs to boot `16e01c55fabb414e8e2eedebab9d3089`
(01:35:37–01:40:37 EDT); the collected previous boot starts at 01:54 EDT.

**OOM confirmed (exact-boot journal reviewed):**
`artifacts/phase1/autoware-startup-kernel.log` records `global_oom` and an out-of-memory
kill at **2026-11-01 05:39:33 UTC**. Swap was **0 kB free / 2097152 kB total**.
The kernel killed host PID 2059 (`component_conta`) in the DriveGuard Docker cgroup;
host and container PID namespaces differ. This confirms WSL-wide memory exhaustion,
consistent with the earlier zero cgroup-limit OOM counters. Another component container
segfaulted in `librclcpp.so` at 05:39:40 UTC; its cause remains unproven and must be
rechecked after memory mitigation. Do not interpret the killed process's virtual-memory
size as resident RAM usage.

**Memory mitigation applied by user:** copied the prepared swap configuration and restarted
WSL from VS Code PowerShell. The supplied `free -h` output confirms **7.5 GiB RAM**,
**6.8 GiB available RAM**, and **8.0 GiB swap / 0 B used** immediately after restart.
The prior 2 GiB swap is now expanded; the RAM allocation remains unchanged. This is a
post-restart capacity check, not evidence of memory headroom under Autoware load.

**Superseding bounded startup result: PASSED (saved reports reviewed).**
`autoware-bridge-20261101T061042176385Z/startup.json` records `startup_observed` for the
180-second observation, 158 total / 156 new nodes, all four required namespace groups,
5078 clock and 1327 nonempty LiDAR samples. The isolated overlay was prepared for this
session. No process-death, constructor-failure, OOM or segfault markers were found in the
saved stack log. Bridge reports show all 14 downstream routes and five command routes
forwarded; this does not establish Windows command consumption. No route or engagement
was requested. No live owned PIDs remained; 63 owned zombies were recorded, so process
reaping still needs attention.

Resource snapshots show minimum available RAM **233648 KiB (~228 MiB)** and maximum
swap use **5145328 KiB (~4.91 GiB)**. Final sampled GPU used/free was 5145/780 MiB
(total reported 6141 MiB). The retry survived, but resource headroom is tight and no
real-time or sustained performance qualification follows from this pass.

**Latest P1-04 loaded raw-camera result: startup observed; FAILED child-exit cleanup.**
Run `autoware-bridge-20261101T174540935650Z` observed **160 nodes** with live final
clock and sensors. Final clock silence was **17 ms**, raw/corrected IMU silence about
**117 ms**, and received frame connectivity remained present. No TCP write-abandonment
line was found in Player.log. Background sampling completed **18** probes, skipped one
request instead of queuing it, and closed with no live sampling thread or pending result.
Resource collection durations ranged about **0.06–1.98 seconds**, now outside sensor
callback processing.

Maximum observer raw IMU receive gap was **1.277 s**, corrected IMU **1.303 s**,
compared with 5.32/5.33 seconds in the prior synchronous-observer run. Matched raw IMU
source age was **20 ms median / 2.050 s maximum**; observer age was **22.4 ms median /
2.120 s maximum**. All **5489 observer IMU samples** matched uniquely. Local callback
interval was **1.118 ms median / 1.279 s maximum**. These results do not establish
0.2-second health compliance, isolated causality between runs, or a driving baseline.

The image worker published **990 images**, counted **58 queue-full drops**, and left
zero enqueues unconfirmed. The main bridge loop gap peaked at **1.023 s**. The worker
was terminated after its two-second grace; exit code **-15**, no live worker afterward.
Autoware cleanup recorded zero live owned PIDs and 63 zombie entries.

**Teardown narrowed:** node destruction ran from monotonic **259.1679 to 260.2860**
(~1.118 s), context shutdown then completed by **260.3011** (~15 ms). The child wrote
the `process_finalization` marker at **260.3026**, yet was alive at the parent deadline
(start 259.1265; close duration 2.0423 s). The stack dump at one second shows node
destruction in progress, but that call subsequently returned; it is not proof that
node destruction was the final hang. The current `process_finalization` marker is
written before faulthandler cancellation and trace-file close, so it cannot distinguish
those operations from later Python/multiprocessing finalization.

**P1-04 priority correction and prepared timing diagnostic (2026-11-01):**
**Opt-in TensorRT startup comparison PASSED (2026-11-01):** added
`0002-tensorrt-cache-first.patch`, a source-pinned patch generator, an isolated build
helper, a bounded comparison runner and a standard-library memory/timing wrapper.
The final overlay compiled successfully; source headers and object layout are
unchanged, default behavior remains selected unless `DRIVEGUARD_TRT_CACHE_FIRST=1`.
It is not activated in setup.py or simulator launches.

Four cases used the same patched library, toggling only the experimental switch:

| Classifier | Switch off: peak RSS KiB / seconds | Switch on: peak RSS KiB / seconds |
| --- | --- | --- |
| Car batch-6 FP16 | 5010560 / 47.589 | 480116 / 2.988 |
| Pedestrian batch-6 FP16 | 5093352 / 50.293 | 477652 / 1.875 |

All four exited cleanly with code 0 and no timeout. Opt-in cases emitted the
cache-validation marker and no builder initialization/build marker. Both engine
hashes remained unchanged. RSS is Linux child-resource maximum, not a sum of
concurrent memory; this is a single ordered standalone comparison, not a full-stack
benchmark. Ruff passed. Evidence:
`artifacts/phase1/tensorrt-cache-check-20261101T223045Z`.

**Next gate:** exercise actual image inference and missing/invalid-cache/profile
fallbacks using isolated model copies, then test a bounded full-stack launch.
No claim yet that camera shutdown or localization is fixed. P1-04 ACTIVE; P1-05
deferred. See [implementation and scope](model-preparation.md).

**Model preparation separated from qualification (2026-11-01):** installed-source
inspection and the last runtime log identify TensorRT initialization/building in
the root CenterPoint and traffic-light containers. Two CenterPoint engine caches
exist; traffic-light caches were absent at inspection. Added read-only
`scripts/inspect_map_consumers.sh` and sequential, bounded
`scripts/prepare_traffic_light_engines.sh`; see [model preparation](model-preparation.md).
Standalone build-only preparation completed both models, without AWSIM/full stack.
The initial wrapper hit a trailing-command error after successful model exits;
fresh cache verification passed exit 0, loaded both engines without recompilation,
and retained matching engine hashes. Evidence and helper versions are archived in
`artifacts/phase1/model-preparation-20261101T215653Z/manifest.json`.
Its car-model builder reports CPU +2774 MiB on kernel-library initialization.
That is a preparation allocation, not an attribution of all retained process memory
or proof of the camera shutdown cause. Cache creation and later runtime loading
must be verified separately. Cached startup still initializes the same large builder
library. Next inspect whether compatible cached engines can load before that builder
is created, preserving inference configuration and fallback behavior. Network-IO
validation warnings and image inference remain unresolved. Whole-map disabling is
not justified by this inspection. P1-04 remains ACTIVE; P1-05 deferred.

**Process memory profiling completed (2026-11-01):** added `process_memory.py`,
five tests, PID start-tick provenance in bridge/worker reports, background collection
in the supervisor, and per-process peak summaries in offline audit version 3.
Only recorded experiment processes are sampled. PID identity is checked before and
after reads; missing fields remain unknown. RSS includes shared pages and is never
summed as unique RAM. A component container may host multiple nodes.
Ruff, Python compilation, five memory tests and five existing audit tests passed.

Run `autoware-bridge-20261101T212918021798Z` retained 18 process snapshots spanning
67 PID/start-tick identities. Largest sampled resident footprints were:

| Process/container | PID | Peak RSS KiB | Peak VmSwap KiB |
| --- | --- | --- | --- |
| Root `pointcloud_container` | 310 | 2544440 | 1009580 |
| Traffic-light node container | 756 | 2537368 | 992652 |
| Pose initializer | 382 | 1534176 | 10948 |
| NDT scan matcher | 354 | 826008 | 232676 |
| Map container | 338 | 759160 | 489248 |

Peaks above can occur at different times; do not add them as simultaneous or unique
physical memory. In the final sample, bridge RSS was 63536 KiB and camera-worker RSS
31940 KiB, substantially smaller than the three largest containers/processes.
Minimum global available memory was **156944 KiB (153.27 MiB)**; peak swap use
**5004480 KiB (4.77 GiB)**. Last collection ended 27.892 s before worker close;
shutdown-memory conditions are still not directly sampled.

Overall run **FAILED** late natural worker exit (**2.3837 s**, exit 0, no force).
Startup observed 158 new nodes; pointcloud overlay remained verified with **961**
nonempty valid clouds and zero invalid layouts. No live owned Autoware PIDs remained
after cleanup. A WSL service `WSAETIMEDOUT` occurred during an optional evidence-copy
call; evidence was eventually exported. No Windows event/kernel log query or system
setting change was performed. Process-profile source modules were archived beside
the evidence after checking their hashes against the deployed inputs.

**Next targeted work:** inspect map/cloud data retained by the root pointcloud,
traffic-light and pose-initializer processes; verify their actual subscriptions and
effective map-loading parameters before preparing a controlled memory reduction.
Do not blindly disable map loading, change comparison profiles or increase RAM/swap.
Evidence: selected run's `phase1-audit.json` and `startup.json.resources[*].process_memory`.
Setup log: `artifacts/setup/20261101T212905330433Z/console.log`.
P1-04 remains ACTIVE; P1-05 remains deferred.

**Saved memory analysis completed:** audit version 2 now summarizes available WSL
memory, swap use, sample validity and shutdown coverage from retained artifacts.
For `autoware-bridge-20261101T204757226939Z`, all 18 resource samples were valid:
minimum available **289140 KiB (282.36 MiB)**, peak swap used **4444748 KiB
(4.24 GiB)**, compared with zero swap at the first sample. This is a memory-pressure
lead during the loaded observation, not proof of the cause of a particular exit wait.
The final collection ended **39.966 s before close began**, so no resource collection
overlaps worker shutdown. The audit explicitly reports this gap instead of inferring
shutdown memory conditions from an earlier sample. Its input hashes now include
`bridge.json`; the audit script hash/version are retained too.

Ruff and all five audit tests passed. Updated evidence is in the selected run's
`phase1-audit.json`. Additional platform-log collection was not approved; no new
Windows/WSL platform logs were collected, and no memory/swap/firewall setting changed.

The previously exported map-loader YAML enables whole-map and partial-map loading.
This is only a source/config candidate: effective runtime values, consumers and
per-process allocation ownership have not been verified. Do not disable whole-map
loading or increase RAM/swap based solely on this export. Next targeted investigation
is effective map-loader configuration/consumers and ownership of the growing memory
footprint, using a separately reviewed passive capture if required. No further loaded
run was launched in this step. P1-04 ACTIVE; P1-05 stays deferred.

**Exit observation added and CPU validated:** new `process_exit_observer.py` samples
only the owned child's Linux proc state, wait channel and raw CPU ticks during close.
PID start ticks are anchored after spawn; later reuse is explicitly terminal.
Sampling intervals and read errors are retained, bounded to 200 rows. Terminal time
is a sampled upper bound, not exact exit time; sample start/end times are explicit.
The monitor sends no signals and attaches no debugger. Its thread has bounded cleanup;
the two-second child acceptance limit is unchanged. `trace_log_closed` only proves
our trace callback finished, not that every Python/native finalizer has completed.

Ruff, five observer tests and ten camera-worker tests passed (Windows sandbox Temp/pipe
restrictions required approved test reruns). CPU ROS run
`camera-worker-lifecycle-20261101T204523957650Z` passed idle/2x2/1920x1080 cases in
0.1395 / 0.1126 / 0.1449 s. All monitors were available, PID-anchored, reached `gone`
and left no thread alive; sampling gaps stayed about 51 ms. The terminal timestamp
was subsequently tightened to the end of each proc read, and all five observer tests
passed again before loaded deployment. No new C++ build was needed.
Instrumented loaded run `autoware-bridge-20261101T204757226939Z` completed and
**FAILED** overall: natural worker exit 2.7737 s, code 0, no force and no live owned
Autoware PIDs. Startup observed 158 new nodes. The pointcloud overlay remained verified:
921 nonempty valid clouds and zero invalid layouts. No new C++ build was needed.

The exit monitor collected 56 samples, with maximum sampling gap 70.4 ms. After
`trace_log_closed`, 15 samples recorded state D, 13 state R, and 18 recorded wait
channel `__folio_lock_or_retry`; disappearance was observed 1.4112 s after that marker.
Thus the delay is not solely late parent observation: the child remained present and
was observed in kernel waits after trace cleanup. The exact file/mapping or initiating
resource condition is not identified. General kernel interpretation: D is an
uninterruptible wait ([proc stat reference](https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html));
the named function waits for a locked folio during fault handling
([Linux source](https://github.com/torvalds/linux/blob/v6.6/mm/filemap.c)). This does
not prove a specific disk, swap, GPU or Windows synchronization cause.

The same run exposed a separate Windows progress-file replacement PermissionError,
which killed only the heartbeat thread. Fixed `Progress.publish_progress` to preserve
console updates, retain an explicit file-error flag, and retry on subsequent ticks.
Both new progress-lock regression tests passed; Ruff passed. This fixes observability,
not the underlying loaded worker exit. The deployed monitor source was archived beside
the run evidence after verifying its SHA-256 against `report.json.input_sha256`.

Next: correlate retained resource/kernel evidence and memory/file pressure with these
folio waits before another loaded run; identify mappings if another capture is needed.
Do not increase the two-second gate or bypass process cleanup. P1-04 ACTIVE,
P1-05 deferred. Setup logs: `artifacts/setup/20261101T204743288280Z/console.log`.

**Point-cloud metadata fix VERIFIED (2026-11-01):** run
`autoware-bridge-20261101T202400535935Z` confirmed the patched shared library in
loaded process maps (`pointcloud_overlay_verified=true`). All **896** observed
filtered clouds were nonempty and layout-valid; **0 invalid layouts** and **0 row_step
mismatch warnings**. Last cloud: base_link, width 26741, height 1, point_step 16,
row_step/data bytes both 427856. Source data, frames and stamps were not rewritten.
The explicit overlay and extra passive subscriber remain experimental conditions;
the original image/install is unchanged. This verifies this metadata fix only.

Overall diagnostic still **FAILED**: startup observed 156 new nodes, but camera-worker
natural exit took **2.494 s**, exceeding the unchanged two-second gate. Exit 0, no force,
zero unconfirmed image enqueues, no live owned Autoware PIDs after cleanup. 841 images
published and 57 queue drops recorded. IMU raw/corrected maximum gaps were **4.874 /
4.943 s**, velocity-twist gap **6.061 s**; final inputs were fresh. Automatic localization
still reported alignment failure status 4. No route or engage requested; firewall unchanged.

Offline audit completed: the largest raw IMU gap overlaps 2.511 s in spin_once,
0.748 s process scan, 0.747 s service discovery and 0.579 s report write. Source
reception continued (15 IMU / 9 clock callbacks). These overlap measurements do not
isolate scheduling/native waits from callback work or prove a causal GPU failure.
Interface capture retained 57 topics and 27 API schemas. Ruff, Python syntax and setup
plan checks passed. Evidence: latest run's `startup.json`, `bridge.json`,
`autoware-stack.log`, `phase1-audit.json` and `report.json`; setup `20261101T202347602393Z`.
**Next:** diagnose the remaining callback/scheduling and post-Python process-exit delay
without changing thresholds; review the automatic localization failure separately.
P1-04 ACTIVE; P1-05 remains TODO/deferred. Do not claim baseline qualification.

**Completed point-cloud build work:** endpoint evidence confirms ring-outlier ->
`pointcloud_before_sync` -> ring-to-concat relay -> localization/perception consumers.
Installed ring-filter source blob `bcea63c4b353b2d064eccc6dfb54820be8636a20`
omits `row_step` in `set_up_pointcloud_format`. Added
`patches/universe/autoware_universe/0001-ring-outlier-row-step.patch`, assigning
width * point_step for the height=1 output. Dry-run application passed.

An isolated source copy is compiling in
`/tmp/driveguard-pointcloud-build-20261101T200035Z`; logs are in
`artifacts/phase1/pointcloud-build-20261101T200035Z/`. The initial whole-package
build was deliberately interrupted to narrow compilation. A launcher-target attempt
was rejected by the shared-library output guard; the corrected build follows CMake's
mapping from the patched source to `pointcloud_preprocessor_filter`. Installed sources
and binaries remain unchanged. The corrected shared-library target compiled and linked
successfully. Library SHA-256:
`4441bc50d0c2bd2faf203baefd5dfccbea1748d2eaab4fd103f6ea0e25cb54f7`.
Isolated overlay prefix: `/tmp/driveguard-pointcloud-build-20261101T200035Z/component-install`.
Runtime validation completed in setup `20261101T202347602393Z`; the metadata fix passed,
while the overall diagnostic failed on late camera-worker exit as recorded above.

Prepared explicit `setup.py --only autoware-camera-raw --pointcloud-overlay <prefix>`
support, library hash verification and loaded-library/filtered-cloud checks. Default
launches remain unchanged. This diagnostic adds one passive filtered-cloud subscription
and records that intervention; it is not the scientific baseline. Ruff, Python compile
and setup plan checks passed. P1-04 remains ACTIVE; P1-05 deferred.

**Validation executed 2026-11-01:** Ruff and both audit tests passed. Initial sandbox
attempt could not access WSL; the approved outside-sandbox retry completed in setup
`20261101T193231555388Z`, loaded run `autoware-bridge-20261101T193246031247Z`.
Overall result **FAILED**: startup observed 163 new nodes, but camera process exited
naturally with code 0 only after **2.752 s**, exceeding the unchanged two-second gate.
No force was used, no live owned Autoware PIDs remained, and the player was stopped
by the check. `trace_log_closed` was reached about 1.325 s after close began; at the
parent deadline the process was still alive after this marker. Therefore completed
Python trace cleanup is not equivalent to completed process exit. Do not relax the gate.

Interface capture **succeeded**: 59 topics with endpoint QoS and 27 `/api/` service
schemas, collected in 6.193 s after observation. Offline `phase1-audit.json` completed.
Raw IMU observer gap **6.522 s**, corrected IMU gap **6.522 s**; 11 source IMU and
5 source clock callbacks occurred inside the raw gap. Overlapping operations include
**3.825 s spin_once** and **0.504 s process-tree scan**, versus node-graph max 0.061 s,
service-graph max 0.371 s and report-write max 0.329 s across the run. A 7.212 s
asynchronous resource probe also overlapped; GPU queries timed out. Correlation does
not isolate callback execution from scheduling/native waits or prove a GPU cause.

Logs also contain automatic localization alignment failure (status 4, 'align server
failed'), IMU timeout and a processed PointCloud2 row_step mismatch (expected 427584,
got 0, frame base_link). No diagnostic route/engage request was made; firewall unchanged.
Next: trace the invalid cloud's publisher/upstream construction, inspect the automatic
localization failure, and separate spin callback work from process-exit latency.
Use retained evidence first; do not repeat an unchanged loaded run. P1-04 ACTIVE,
P1-05 TODO/deferred. Evidence is under the loaded-run directory above; setup console
and state files retain command/progress results.

Lead work update: added read-only `interface_snapshot` to the supervisor. After the
timed observation, it captures sensor/vehicle/control endpoint identities and QoS,
plus installed `/api/` service request/response field schemas in
`startup.json.runtime_interfaces`. It makes no service calls. Capture is before stack
cleanup so endpoints are not intentionally removed first. Existing host deadline is
unchanged; capture duration is retained and errors remain visible.
The runtime interface record now lists eight source-backed API operation groups from
the latest saved service graph and separates schema discovery from execution semantics.
New capture code has not been compiled/run; validation must happen in VS Code.

User requires P1-04 completion first. P1-05 is TODO/deferred; its draft contract is
reference material only. No further P1-05 implementation or live qualification until
the P1-04 interface and timing acceptance review passes.

Added bounded `observer_work` timing to `autoware_startup_supervisor.py`: spin,
process-tree scan, log read, node/service discovery, health snapshot and report write.
Each operation retains counts, maximum duration and its 20 slowest intervals >=50 ms.
The offline audit now correlates retained intervals against the largest IMU gap and
explicitly distinguishes absent instrumentation in older runs. No callback/QoS/rate,
clock, firewall or acceptance threshold was changed. Instrumentation observes spin
duration including callback processing; it cannot by itself isolate native scheduling.
Changes are prepared, not runtime-tested. Old evidence cannot retroactively prove
which observer operation caused the gap.

Next in VS Code: Ruff, the two audit tests and the existing saved-run audit. If they
pass, run one bounded 180-second `autoware-camera-raw` diagnostic to capture timing.
Then complete `runtime-interfaces.md` with actual QoS, frames, units, clock behavior
and AD API request/response contracts before marking P1-04 DONE. A narrow startup
pass alone is insufficient. P1-05 stays deferred throughout this work.

**Earlier P1-05 draft preparation (now deferred by user):**
Saved traces place the largest raw-IMU observer gap at Linux monotonic
186.060522390–193.587333034 s. The bridge received **262 IMU and 410 clock samples**
during that interval, so it was not a total source-reception outage. The overlapping
background resource probe ended at 186.764084917 s; overlap alone is not causation.
Observer graph/service queries, process-tree scans, report writes, scheduling and DDS
delivery remain possible contributors; no simulator-rate or clock changes are justified.

Created [ground-truth contract and task sequence](ground-truth-contract.md),
`scripts/audit_phase1_evidence.py` and two focused tests. The audit checks trace
session/boot identity, correlates the largest observer gap and retains evidence hashes.
It launches no simulation and cannot grant scoring readiness. Scripts/tests are prepared,
not executed. Source review found simulator-derived speed and position candidates, but
GNSS does not assign orientation, ground-truth odometry is absent from the captured graph,
and independent ego collision/route truth is not established. P1-05 now tracks this
preparation; qualification still depends on resolving the P1-04 contract and timing gaps.
**Next terminal checks:** Ruff, `test_phase1_evidence_audit.py`, then the offline audit
against `autoware-bridge-20261101T182744285955Z`. Next runtime work is passive direct
simulator position/velocity capture, followed by a reviewed, versioned ego truth exporter.

**Earlier P1-04 loaded diagnostic PASSED narrowly (2026-11-01, evidence reviewed):**
Run `autoware-bridge-20261101T182744285955Z` reports `passed` after a 180-second
raw-camera startup observation: **169 new nodes**, 8,034 clock and 1,740 LiDAR
observer samples, all four namespace groups, no fatal log markers and no recorded
active-window TCP write errors. No route or engage was requested; firewall unchanged.
The camera worker exited naturally with code 0 in **1.8869 s**, inside the unchanged
two-second deadline (`grace_exceeded=false`), reaching `trace_log_closed` without
forced termination. It published **1,020 images**, dropped **51** on queue full and
left zero unconfirmed enqueues. Stack snapshots show node destruction taking about
1.142 s before returning; they are not evidence of a permanent hang. This single
successful exit does not establish a repeatable fix for the previous intermittent failure.

Sensor health remains unqualified: raw IMU callback gap **7.5268 s**, corrected IMU
gap **3.0989 s**, despite fresh final callbacks. Exact-match analysis (5,122 IMU
samples) shows source header age median **23.1 ms**, maximum **1.5862 s**; local
callback interval median **1.085 ms**, maximum **409.2 ms**. These are Linux callback
measurements, not end-to-end latency or packet-loss estimates. Resource sampling
closed cleanly (18 probes); no live owned Autoware PIDs remained, with 61 zombies
reported. The final camera-reader count was zero after stack shutdown, so that
snapshot cannot qualify delivery to a live subscriber.

Evidence: [report.json](../artifacts/phase1/autoware-bridge-20261101T182744285955Z/report.json),
adjacent `startup.json`, `bridge.json`, `timestamp-analysis.json` and
`camera-worker.teardown.log`; setup log `artifacts/setup/20261101T182739881776Z/console.log`.
**Next:** correlate the 7.53-second raw-IMU gap with source trace, observer activity,
resource intervals and stack logs before changing configuration or repeating load.
P1-04 remains ACTIVE; P1-05 and the manual driving baseline remain pending.

**Earlier P1-04 user-terminal revalidation PASSED (2026-11-01):** Ruff and all ten worker
tests passed in VS Code PowerShell. Saved run
`camera-worker-lifecycle-20261101T182512565289Z` passed all three cases: idle
**0.1112 s**, 2x2 RGB **0.0913 s**, and 1920x1080 RGB **0.1385 s** shutdown.
All exited 0, reached `trace_log_closed`, remained within the two-second deadline,
and left no live worker. Both image cases confirmed their single publication with
zero queue drops or unconfirmed items. Both had zero matched readers, so this
does not qualify loaded subscriber delivery or resolve the loaded cleanup failure.
Evidence: [lifecycle.json](../artifacts/phase1/camera-worker-lifecycle-20261101T182512565289Z/lifecycle.json)
and adjacent `report.json`; setup log `artifacts/setup/20261101T182512348846Z/console.log`.
**Next:** one bounded `python setup.py --only autoware-camera-raw --startup-seconds 180`
run in VS Code PowerShell to exercise the new exit tracing under load. Review deadline
overruns, late natural exit, stack logs and sensor evidence. P1-04 remains ACTIVE.

**Earlier P1-04 shutdown validation PASSED (2026-11-01, agent-executed):** Ruff passed,
all ten worker tests passed, and all three background-sampler tests passed. Initial
sandbox attempts hit Windows pipe/Temp access restrictions and WSL access failure;
approved reruns passed. Command/progress logs are in
`artifacts/setup/20261101T181724503560Z/console.log`. The
[three-case lifecycle report](../artifacts/phase1/camera-worker-lifecycle-20261101T181724638560Z/lifecycle.json)
passed idle (0.1274 s), 2x2 RGB (0.0868 s), and 1920x1080 RGB (0.1354 s).
All exited 0 within the unchanged two-second deadline, without forced termination or
live workers. Both image cases published their only enqueue with zero unconfirmed
items. Each trace reached worker return, Python atexit, watchdog cancellation and
`trace_log_closed`. Input hashes and commands are retained in the adjacent report.json.

Prepared worker/lifecycle diffs were reviewed against the source copies retained in
the earlier `camera-worker-lifecycle-20261101T173823418718Z` capture (the current source
files are untracked). No shutdown code change was needed for this validation.
No AWSIM, Autoware or loaded diagnostic was launched. The existing dev container was
started and retained; firewall settings were unchanged. This validates the unloaded
lifecycle and tracing, not a fix for the loaded child-exit failure. P1-04 remains ACTIVE.
**Next:** repeat the bounded 180-second `autoware-camera-raw` diagnostic with the prepared
tracing; inspect the two-second deadline, any late natural exit, finalization phases
and repeated stack dumps alongside sensor/resource evidence. Localization and P1-05
remain pending.

**Earlier P1-04 preparation (CPU validation now passed above):** post-ROS tracing now records worker return, Python
`atexit`, watchdog cancellation and log close separately. Stack capture repeats every
250 ms and stays armed after the worker target returns. Experimental bridge/lifecycle
checks allow five additional seconds of observation after the unchanged two-second
acceptance deadline. `grace_exceeded` still fails the check even if exit is natural.
The CPU lifecycle check now covers idle, 2x2 RGB and 1920x1080 RGB diagnostic cases.
Two new worker tests cover trace lifetime and rejection of a natural late exit.
The planned Ruff, ten worker tests and three-case CPU lifecycle check have now passed;
see the revalidation above for the current next step.
Keep the observer's background sampling; P1-04, localization and P1-05 remain open.
No agent terminal commands or system-setting changes were made during this review.

**P1-04 CPU-only lifecycle validation PASSED (saved report reviewed):**
Ruff passed, all **three background-sampler tests** passed, and all **eight worker tests**
passed. Run `camera-worker-lifecycle-20261101T173823418718Z` passed both real ROS cases.
Idle close took **0.1293 seconds**; close after one tiny diagnostic image took
**0.0791 seconds**. Both processes exited **0**, reached `process_finalization` after
ROS teardown, required no forced termination and left no live image worker. The one-frame
case published its only enqueue with zero queue drops or unconfirmed items. No application
sensor/control topic or inference workload was used. The original two-second grace held.

This establishes that the basic worker lifecycle can complete without stack load. It
does not reproduce large-image traffic, heavy subscriber/resource pressure or the earlier
loaded cleanup failure, and does not establish a confirmed fix for that failure. The
background sampler is unit-tested; its GPU polling path under load remains to be exercised.

**Next P1-04 run:** repeat only the 180-second `autoware-camera-raw` diagnostic with the
new nonblocking observer and teardown phase/stack logging. These changes provide new
evidence, so this is not an unchanged retry. Compare sensor callback gaps/source IMU
age, resource collection durations, image queue counts, TCP errors and natural worker
exit. If cleanup fails, inspect `phase_at_force` and `camera-worker.teardown.log` before
changing cleanup timeouts or lifecycle order. Keep this as experimental; localization,
sensor-health qualification and P1-05 remain pending. No agent terminal commands were run.

**Earlier lifecycle/observer changes (host tests and unloaded ROS lifecycle now passed above):**
New explicitly selected stage `camera-worker-lifecycle` starts the existing dev container
if needed, refuses a detected live stack/bridge session, and runs two CPU-only publisher
cases: idle, then one 2x2 RGB image on `/driveguard/diagnostics/camera_lifecycle/image_raw`.
No AWSIM, Autoware or inference is launched and no application sensor/control topic is
published. This checks ROS publication/teardown, not downstream image consumption.
The original two-second worker shutdown grace remains unchanged.

The real worker now writes teardown-entered, node-destroy, context-shutdown, ROS-teardown-
complete and process-finalization phases. `stopped` is only written after ROS teardown
returns. A one-second repeating faulthandler watchdog writes `camera-worker.teardown.log`
if a phase stalls; parent metrics record exit code, close duration and phase at forced
termination. Forced cleanup still fails. Loaded runs export the teardown log too.

The startup observer now uses a single in-flight background resource sampler. `poll()`
never waits for external GPU queries; pending probes cannot accumulate. Results retain
requested/start/end monotonic times, collection duration and errors. Resource samples are
interval observations, and may finish after the sensor observation window. A sampler
that cannot finish shutdown within its bounded grace changes the report to cleanup
incomplete. Graph discovery, logging and shared scheduling can still affect callbacks;
this removes resource-query waits, not all observer overhead or real source-side stalls.

Created `scripts/background_sampler.py`, `scripts/test_background_sampler.py` (three
focused concurrency/error checks), and `scripts/check_camera_worker_lifecycle.py`.
Modified the worker, its tests (now eight), observer, session runner, setup stage wiring
and Ruff coverage; tracker/flow/local-to-cloud/DDS docs updated. No source stamps,
QoS, image queue policy, resource limits, firewall rules or sensor acceptance bounds
are relaxed. No agent terminal commands were executed.

**Next:** Ruff; sampler tests; worker tests; then the CPU-only lifecycle stage in
VS Code. Inspect `lifecycle.json`, each case's `camera-worker.json`, teardown log and
outer `report.json` in `artifacts/phase1/camera-worker-lifecycle-<UTC>/`. Do not run
another loaded raw-camera stage until the lifecycle result identifies the failing phase.
The code is prepared, not a confirmed teardown fix. P1-04 remains ACTIVE.

**Latest P1-04 raw-camera result: startup observed; overall diagnostic FAILED cleanup.**
Ruff and all **six worker tests** passed. Run
`autoware-bridge-20261101T170158847517Z` returned `startup_observed` with **165 nodes**,
**7309 clock / 1593 LiDAR** samples, **4531 raw / 2926 corrected IMU** samples, and the
received static IMU frame chain. Final clock silence was **2.47 ms** and raw IMU silence
**22.50 ms**. No TCP write-abandonment line was found in this run's saved Player.log.
This is a bounded startup observation, not full sensor/perception or driving readiness.

The raw input path was exercised. Maximum image enqueue-callback duration was
**11.18 ms**; explicit serialization was not performed. Maximum main-loop gap was
**2.258 s**, down from 6.799 s in the typed-image isolation run. The child published
**932 images**, counted **70 queue-full drops**, and left zero enqueues unconfirmed.
It wrote `stopped` before ROS teardown, but required forced termination to exit; no
image worker remained alive. The bridge correctly failed clean-shutdown qualification
and the outer setup stage returned failure. Do not turn that failure into a pass.

All **4531 observer IMU samples** had unique source matches. TCP-callback to local
callback interval was **1.057 ms median / 2.755 s maximum**. Source signed IMU age
was **21.3 ms median / 1.3786 s maximum**, and observer age **23.1 ms median / 1.4086 s
maximum**. Compared with the prior typed-isolation maximum source age of 33.28 seconds,
this is an improvement in these runs, not proof of isolated causality or 0.2-second
health compliance. Raw/corrected IMU callback gaps reached **5.32/5.33 seconds**.

The three largest observer IMU gaps overlap resource-sampling calls at monotonic
175.48, 190.09 and 203.65 seconds. These synchronous calls can stall the observer
itself; no GPU query timed out in this run, but successful queries are not necessarily
instantaneous. Source-side IMU callbacks independently had a maximum 3.45-second gap.
Thus observer gaps must not all be attributed to transport. Sampled available RAM
fell to **214192 KiB (~209 MiB)**, so resource headroom remains tight.

**P1-04 next action:** instrument exact ROS image-worker teardown phases and reproduce
its exit behavior in a small lifecycle check without AWSIM/Autoware/GPU workload.
Keep forced cleanup as a failure. Make observer resource sampling nonblocking before
interpreting callback gaps as sensor liveness, while retaining capture duration/clock
provenance. Review image subscriber contracts and drops before any perception baseline.
Localization and P1-05 remain pending; no system configuration was changed in this review.

**Earlier raw-camera implementation (now tested/exercised above):**
New explicitly selected stage `autoware-camera-raw` retains the loaded isolated image
publisher process and its one-pending/drop-newest queue, but changes only Image receipt
to `create_subscription(..., raw=True)`. The callback requires immutable serialized
bytes and passes the same payload to IPC without invoking image serialization. Typed
Image conversion is avoided on that receive path; native DDS copies and IPC/pickle
work remain, so this is not a zero-copy or kernel-memory fix.

The typed camera-isolation and synchronous baseline modes remain separate. Raw mode
requires isolation and a loaded startup; ordinary full/resume runs skip experimental
stages unless explicitly selected. Source stamps, camera bytes, route/QoS settings,
clock/IMU tracing, pass criteria and queue accounting are preserved.
`bridge.json` and visible camera status now report input mode, received callback count,
received payload bytes, maximum enqueue-callback time and main-loop gap. Explicit
serialization duration is `null` in raw mode (not performed), not a measured zero.

Modified `scripts/camera_publish_worker.py`, `scripts/ros_transport_bridge.py`,
`scripts/check_autoware_bridge.py`, `scripts/test_camera_publish_worker.py`, and
`setup.py`; tracker, flow, local-to-cloud and DDS docs updated. No new files. The worker
test suite now has six cases, including byte identity/no serializer use, strict rejection
of non-byte raw payloads, and the typed comparison path. Actual ROS raw subscription,
image consumption, scheduling and worker teardown still require runtime validation.

**Next VS Code checks:** Ruff, `python -m unittest discover -s scripts -p
 test_camera_publish_worker.py`, then `python setup.py --only autoware-camera-raw
 --startup-seconds 180`. The agent has not executed these tests/commands. Compare raw
and typed runs using main-loop gaps, received IMU age and silence, TCP errors, queue
drops, worker cleanup, matched image readers and resource pressure. Do not relax
thresholds or interpret a diagnostic startup pass as a driving/perception baseline.
P1-04 remains ACTIVE; P1-05 and localization remain pending.

**P1-04 platform logs collected and reviewed:** Ruff and all **six** focused window/path
tests passed. Evidence ID `platform-diagnostics-20261101T165330207103Z` covers camera
run `autoware-bridge-20261101T131546905053Z`, with the requested UTC margins. Windows
System/Application queries read 17/8 records, selected zero matching warning/error/GPU
provider events, and reached no query cap. This supplies no positive Windows reset
evidence; it does not rule out an unlogged driver stall. WSL journal retention includes
the failed-run boot and the selected failure window; 147 excerpt lines are keyword
context, not 147 independent failures.

At **13:18:48.781424 UTC**, the kernel logged `nvidia-smi: page allocation failure:
order:4`. Its stack passes through `p9_fcall_init`, `p9_client_read`, `v9fs_issue_read`
and `filemap_fault`: a kernel/filesystem-read allocation failed, not a confirmed GPU
VRAM allocation or driver reset. The dump records **8387936 KiB free swap out of
8388608 KiB**. No OOM-kill or explicit GPU-reset/Xid marker was found in this retained
window. Repeated dxg adapter-query ioctl warnings also appear during boot; those alone
do not establish a reset. A 12.1 ms hrtimer interrupt warning also appears.

The player TCP write-abandonment timestamp was **13:18:34.248301 UTC**, preceding the
allocation warning by about 14.5 seconds. Thus the warning confirms allocator pressure
during the failed run but cannot be called the initiating cause of the TCP stall.
The later systemd poweroff timeout/new boot occurred after the run finished at 13:20:26
UTC and is not treated as its cause.

**P1-04 next action:** remove the remaining measured main-process image conversion
from a separately labeled camera diagnostic (raw serialized image receipt), while
retaining stamps, route QoS, queue accounting and the synchronous baseline. Compare
clock/IMU silence, source age, CPU/memory headroom, TCP errors and worker cleanup before
any baseline claim. Investigate peak load rather than increasing swap or relaxing stale
sensor thresholds. No additional runtime retry or system-setting change was made during
this review. Full loaded liveness, localization and P1-05 remain pending.

**Earlier platform-collector preparation (now tested and executed above):**
New opt-in setup stage `platform-diagnostics --diagnostic-run <run-directory>` derives
a UTC window from the selected run ID and `report.json.finished_utc`, with one-minute
margins. For camera-isolation run `autoware-bridge-20261101T131546905053Z`, that is
13:14:46.905053–13:21:26.204236 UTC on November 1. Selection is restricted to this
repository's phase1 artifacts and bounded to a two-hour run duration.

The Windows helper exports System/Application warnings/errors and display, NVIDIA,
DxgKrnl, WHEA, resource-exhaustion and application-crash providers for that window,
with a 5000-record query cap per log and explicit partial/unavailable statuses. The
WSL collector queries `_TRANSPORT=kernel` across retained boots rather than `-k`
(which would select the current boot), saves boot ranges and a keyword/context excerpt.
Empty windows do not rule out unlogged failures or unavailable historical coverage.
No logs are enabled/cleared, no settings change, and no simulator/container/Autoware
is launched. WSL may start to read retained journals; it is never restarted or shut down.

Created `scripts/collect_platform_diagnostics.py`,
`host/collect-windows-platform-events.ps1`, and `scripts/test_platform_diagnostics.py`
(six ROS/PowerShell-free UTC-window/path tests). Modified setup stage wiring and Ruff
coverage; tracker, flow and DDS instructions updated. Runtime access failures are saved
and produce a partial result, with no automatic administrator escalation.

**Next:** lint, run the six focused tests and collect this exact run's platform logs in
VS Code. New code/tests have not been executed by the agent. Outputs go to a fresh
`artifacts/phase1/platform-diagnostics-<UTC>/` folder. Review events before attributing
GPU timeouts to a reset or making another loaded change. P1-04 remains ACTIVE.

**Latest P1-04 camera-isolation result: INCOMPLETE (reports reviewed).**
Run `autoware-bridge-20261101T131546905053Z` exercised the new process path with
158 startup nodes, but final clock silence was **62.59 seconds**, raw/corrected IMU
silence **55.10 seconds**, and vehicle-twist silence **62.59 seconds**. Last relative
IMU header age was only 20 ms because the reference clock also stopped; this is not
a freshness pass. No fatal Autoware log markers or live owned Autoware PIDs remained;
63 zombie entries were recorded. The pasted output starts at the runtime command and
does not establish results for the host worker tests or Ruff invocation.

The child published **545 images**, counted **3 queue-full drops**, and had no
unconfirmed enqueues at shutdown. Maximum child publish time was **0.421 s** and
maximum queue wait **0.762 s**. The child wrote `stopped` before ROS teardown, but did
not exit within its grace period: forced termination was required and the bridge
correctly failed cleanup qualification. No image worker process remained alive.
Its last matched-reader snapshot was zero, which is not proof of downstream image
consumption or a full-window subscriber count.

The main bridge still spent up to **2.636 seconds serializing an image**, with maximum
main-loop gap **6.799 seconds**. Thus moving publication alone did not isolate all image
conversion work. Tracing uniquely matched all **3224 observer IMU samples**, with local
callback intervals **0.896 ms median / 1.322 s maximum**. Source and observer IMU header
ages both reached **33.279976417 seconds**. The traces analyzed without malformed rows.
Windows `Player.log` again recorded `tcp abandoning write on blocking socket 3008 after
0 bytes`. Two late GPU queries timed out after five seconds, and sampled available RAM
fell to **224528 KiB (~219 MiB)**. GPU query timeouts alone do not prove a driver reset.

**P1-04 next action:** inspect Windows display/GPU/resource events and retained WSL
kernel logs for the exact 13:15–13:21 UTC failure window before another loaded retry.
Then consider a separately labeled raw-serialized image receive path to remove the
remaining main-process image conversion, preserving stamps/QoS and retaining counted
queue behavior. Do not promote the diagnostic to a baseline or increase timeouts to
hide stalled delivery. Localization and P1-05 remain pending.

**Earlier camera-isolation implementation (runtime exercised above; host tests not confirmed here):**
New explicitly selected stage `autoware-camera-isolation` runs the normal bounded stack
startup with a separate spawned process for downstream `sensor_msgs/msg/Image` publication.
It is skipped in ordinary full/resume runs unless selected by `--only` or started directly
with `--from-stage autoware-camera-isolation`. The baseline bridge remains synchronous.

The image worker has its own UDP-domain-43 ROS participant and unchanged route QoS.
The TCP-side image callback serializes the unchanged message, then uses nonblocking IPC:
one in-flight plus one pending image, **drop newest on queue full**, with explicit counts.
CameraInfo and all non-image callbacks remain in the original bridge. This changes image
delivery semantics and the publisher graph, so a diagnostic pass is not a driving or
perception baseline. Remaining serialization, TCP receive and system resource contention
are not isolated by this experiment.

`bridge.json.camera_isolation` and `camera-worker.json` record enqueued/published counts,
queue-full drops, unconfirmed shutdown items, queue wait, in-flight timing, matched image
readers and forced termination. The bridge also records maximum main-loop gap and image
serialization duration. Console `CAMERA DIAGNOSTIC` lines expose progress every ~15 seconds.
The worker uses spawn rather than fork, closes before shared bridge teardown, and arms a
Linux parent-death signal so an unexpectedly killed bridge cannot leave the ROS image
worker running. Forced worker cleanup causes a diagnostic failure. This lifetime path
requires runtime validation in the Linux container; ROS-free tests cover bounded enqueue
and cooperative/forced owned-process shutdown on the host.

Created `scripts/camera_publish_worker.py` and `scripts/test_camera_publish_worker.py`.
Modified `scripts/ros_transport_bridge.py`, `scripts/check_autoware_bridge.py`, `setup.py`,
and Ruff include coverage in `pyproject.toml`; tracker/flow/DDS documentation updated.
No source stamps, route configuration, QoS, firewall or WSL resource settings were changed.
No agent terminal commands have run. Next: Ruff, the three worker tests, then the
180-second camera-isolation stage in VS Code. Inspect image drops, source IMU age,
matched callback intervals, full-window liveness, TCP errors, resource pressure and worker
cleanup together. P1-04 stays ACTIVE; localization and P1-05 remain pending.

**Latest P1-04 transport-only result: PASSED (reports reviewed).**
Ruff passed and run `autoware-bridge-20261101T070615492527Z` completed in
`bridge-sustained` mode with vehicle commands disabled and no Autoware launch. Both
receivers completed approximately 180 seconds: receiver 1 recorded **9139 clock / 1666
LiDAR / 5001 IMU** samples; receiver 2 recorded **9136 clock / 1666 LiDAR**. Receive
spans were about 168 seconds for clock and 166 seconds for LiDAR after startup. Clock
maximum callback gap was ~0.141 seconds, maximum advancement gap ~1.215 seconds,
and LiDAR maximum callback gap ~0.309 seconds. Final silence remained within bounds.
No active-window TCP write abandonment was recorded.

Both traces completed without malformed rows, cap overflow or write errors. All **5001
observer IMU samples** had unique exact source matches. Matched IMU callback intervals
were **0.804 ms median / 12.216 ms maximum**; signed header age at both boundaries
was **20 ms median / 130 ms maximum** (minimum -60 ms reflects received clock context).
This is an observed timing distribution, not a formal freshness or latency qualification.
Clock duplicate identities were excluded by the matcher as intended.

Compared with loaded run `autoware-bridge-20261101T065055860714Z`, maximum matched
source IMU age fell from **36.57 s to 0.13 s**, and maximum matched local callback interval
fell from **2.532 s to 0.0122 s**. Sampled WSL available RAM stayed at least **6837784 KiB
(~6.52 GiB)**, all 8 GiB swap remained free, and GPU used/free settled at 3800/2125 MiB.
Maximum camera publish duration was **22.8 ms**, versus **2.284 s** in the loaded run.
The comparison is associated with application load/topology: Autoware subscribers and
reverse vehicle-command traffic were absent, and these were separate boots/runs. It
does not prove a single cause or qualify the full loaded stack.

**P1-04 next action:** prepare an explicitly labeled loaded diagnostic that isolates
bridge camera-publication blocking from other callbacks, retaining source stamps and
route/QoS settings and recording scheduling/queue evidence. Compare the same source/observer
timing and resource metrics before further parameter changes. Avoid another unchanged
full-stack retry or claiming that additional swap solved real-time performance. Full-stack
liveness, localization initialization and P1-05 ground-truth qualification remain open.

**Earlier sustained transport-only preparation (now executed above):**
New setup stage `autoware-transport-sustained` runs the existing Windows player and
unchanged TCP 42 / UDP 43 bridge with two independent receivers for a full 180-second
window by default (`--transport-seconds`, 30–300). Unlike the earlier short bridge
check, both probes use `--sustained` and cannot exit after three clouds. Receiver 1
also records clock/raw IMU timestamps for the same matched-sample analysis.

The stage launches no Autoware stack and forwards no vehicle commands. It refuses an
existing standard Autoware launcher and rejects Autoware namespaces found in final
receiver graphs. It retains existing provisional clock/LiDAR acceptance: advancing clock,
no backward steps, receive spans at least half the observation window, and no callback
gaps, final silence or clock stalls above 5 seconds. This is not an IMU freshness pass.
Windows TCP write abandonments are checked before intentional bridge shutdown and cause
a sustained-test failure. Periodic memory/GPU snapshots and visible receiver counts
are recorded; snapshot monotonic times belong to the Windows host and are not directly
comparable to the Linux trace clock. Traces/analysis are exported on failure when available.

Changed code: `setup.py`, `scripts/check_autoware_bridge.py`, and
`scripts/probe_simulator_topics.py`; no new files. The probe imports the shared trace
helper only when requested, preserving standalone DDS callers that copy just the probe.
No QoS, source timestamps, routes, firewall or WSL resource settings are changed.
The comparison removes Autoware subscribers and reverse command traffic as well as
compute load; results must remain distinct from the full-stack run.

**Next VS Code command:** Ruff, then
`python setup.py --only autoware-transport-sustained --transport-seconds 180`.
These changes await user lint/runtime execution; no agent terminal commands were run.

**Latest P1-04 tracing run reviewed: startup INCOMPLETE; analysis available.**
Run `autoware-bridge-20261101T065055860714Z` followed seven passing ROS-free trace tests
(the pasted output does not include the Ruff invocation). The 180-second startup found
163 nodes but failed final liveness: clock silence was **33.04 seconds**, raw/corrected IMU
silence about **28.44 seconds**, and LiDAR also stopped. No fatal stack-log markers or
remaining live owned PIDs were recorded. This latest run supersedes earlier startup passes
for current readiness; startup is not qualified as reliably repeatable.

Both timestamp traces completed with no malformed rows, write errors or cap overflow,
and boot/session IDs matched. All **4140 observer raw IMU samples** had unique exact
source matches. Their TCP-callback to observer-callback intervals were **0.859 ms median**,
**2.532 seconds maximum**. IMU signed age versus the received source clock reached
**36.569974086 seconds already at the TCP-side callback** (median ~65.7 ms).
Observer ages were similar (median ~66.1 ms; same maximum). Thus local forwarding alone
does not explain the large IMU ages; upstream generation, Windows DDS/TCP or TCP-side
receive scheduling/queueing remain candidates. This is not calibrated end-to-end latency.
Clock analysis excluded 1135 ambiguous common identities; unmatched counts are not loss rates.

`Player.log` records `tcp abandoning write on blocking socket 4256 after 0 bytes`.
The bridge last forwarded clock and most state/sensor routes near monotonic 202–203 s,
then the last queued IMU near 207 s. Camera publish calls reached **2.284 seconds** in
the shared bridge executor. These establish TCP write and scheduling concerns, not a
proven single cause. Sampled available RAM fell to **156900 KiB (~153 MiB)** and the
final sampled GPU free memory was 507 MiB.

**P1-04 next action:** investigate the Windows TCP write stall with a controlled sustained
transport-only observation and then compare under stack load. Capture source callback
progress and player TCP errors before changing QoS or moving camera work. Preserve
message stamps and keep full-stack versus reduced-load evidence separate. Do not
initialize localization or proceed to P1-05 scoring contracts on this liveness result.

**Earlier P1-04 timestamp tracing implementation (now executed above):**
The bridge now records `/clock` and raw IMU callback receipt, publish start/return,
unchanged message stamp/frame and serialized SHA-256. The local startup observer records
the same identities at callback receipt. Buffered JSONL traces are capped at 200000 sample
rows per process and report overflow/write errors. Matching uses exact topic, stamp, frame
and payload hash; duplicate identities are excluded rather than guessed. Analysis requires
the same Linux boot ID and session before comparing monotonic times.

New files: `scripts/timestamp_trace.py` (shared recorder and host-side analysis) and
`scripts/test_timestamp_trace.py` (ROS-free matching/integrity tests). Modified runtime
files: `scripts/ros_transport_bridge.py`, `scripts/autoware_startup_supervisor.py`, and
`scripts/check_autoware_bridge.py`. `pyproject.toml` includes the new files in Ruff.
The session runner exports `bridge-timestamps.jsonl`, `observer-timestamps.jsonl` and
`timestamp-analysis.json` in its existing evidence directory, including after a failed
startup when traces are available. Analysis errors do not change the startup verdict.

Intervals cover TCP-side bridge callback to local observer callback, not Windows publication
or the TCP ingress path. Header ages compare against each process's latest received
clock, not calibrated one-way latency. Bridge rows cover completed publish calls.
Unmatched counts are not a loss rate (observer windows/QoS differ); exact serialized hashes
may also leave unmatched samples. No timestamps, QoS, routing or pass criteria are changed.

**Next user terminal checks:** Ruff; `python -m unittest discover -s scripts -p
 test_timestamp_trace.py`; then the 180-second bounded startup. New code/tests have not
been executed by the agent. Review source versus observer ages and matched callback
intervals before attributing the stale IMU to simulator generation or transport backlog.

**P1-04 passive sensor diagnostic executed; evidence reviewed:** Ruff passed and run
`autoware-bridge-20261101T062815987687Z` again returned `startup_observed`, with
159 nodes. `sensor_health` reports no missing expected streams and zero clock/header
regressions. It received the static chain `base_link -> sensor_kit_base_link ->
tamagawa/imu_link`; corrected IMU arrived in `base_link`. Thus the IMU frame chain is
present in this observer; do not diagnose a permanently absent static transform from
the earlier startup warnings. This remains received-graph evidence, not a tf2 lookup
in each consumer.

The final raw IMU count was 4599 and corrected IMU count 2295. Both carried the same
last stamp, **10.895254096 seconds behind the latest received clock**; console snapshots
showed more than 30 seconds of age earlier. Callback silence was only about 0.25 seconds,
so ongoing delivery alone does not establish fresh sensor timestamps. Converted twist
count was 399 with final header age zero; that converter timestamp does not independently
prove freshness of the original vehicle-state measurement. No dynamic `/tf` was observed
and no `map`/`base_link` path exists yet, consistent with localization not initialized.
No live owned processes remained; 26 zombie entries were recorded.

**P1-04 next action:** instrument timestamps at TCP-domain receipt, local-domain publish
and local observer receipt for IMU and clock. Compare matching samples to distinguish
simulator timestamp generation from transport/callback backlog; age versus a received
clock is not calibrated one-way latency. Do not overwrite stamps, add a duplicate static
transform, or relax the 0.2-second gyro-odometer tolerance to hide this failure. Pose/route
initialization and P1-05 independent ground-truth qualification remain pending.

**Earlier P1-04 diagnostic preparation (now executed above):** the bounded startup supervisor
now passively subscribes to raw/corrected IMU, converted vehicle twist, `/tf` and
transient-local `/tf_static`. `startup.json.sensor_health` records header frame/stamp,
signed age versus the latest received clock, callback silence/gaps, stamp regressions,
missing streams and received TF edges with transforms. It reports connectivity paths
from `base_link` to sensor frames and between `map`/`base_link`; these are graph evidence,
not time-valid tf2 lookups or a sensor-health pass. No transforms, messages or parameters
are changed. New `SENSOR HEALTH` lines will appear in the visible terminal.
Run Ruff, then the same 180-second startup stage in VS Code; inspect the new evidence
before changing any frame configuration or initializing a pose. This new instrumentation
has not been linted or executed by the agent.

**Next gate: sensor/TF health before localization initialization.** Persistent errors
report missing `base_link` to `tamagawa/imu_link` TF, stale IMU/twist inputs (IMU age
reaching tens of seconds), distortion-corrector timestamp warnings and emergency-stop
service timeouts. `robot_state_publisher` lists the IMU segment, so do not add an invented
static transform: inspect actual TF connectivity, QoS and timestamps first. Clock publish
calls in the bridge reached 2.146 seconds, another timing concern. `map`/`base_link`
connectivity and EKF initialization are also pending; pose initialization must follow
sensor-health verification. Phase 1 remains ACTIVE; manual driving and A/B comparison
have not been attempted. No agent terminal commands or firewall
changes were made.
`flow.html` retains the failed startup state and labels the correction as prepared.

**Sustained liveness passed; saved report reviewed:** the user's VS Code run
`windows-wsl-dds-20261101T030557303854Z` passed its 120-second observation. The JSON,
read directly without terminal execution, records **10601 clock / 1113 LiDAR** samples,
approximately **96.73 / 10.32 Hz** over receive spans 109.58 / 107.72 seconds, maximum
receive gaps **0.0602 / 0.1621 seconds**, no recorded backward clock step, and maximum
clock-advancement gap 1.2875 seconds. Final stream silence was 0.0034 / 0.0318 seconds.
These are receiver-side observations, not a calibrated latency or drop-rate qualification.
Evidence: [topics.json](../artifacts/phase1/windows-wsl-dds-20261101T030557303854Z/topics.json).
The capture was on October 31 local time (November 1 UTC); review was November 1.

**Autoware bridge check passed (user-run; reports reviewed):** capture
`autoware-bridge-20261101T044127519193Z` records effective domains [42, 43], with each
independent UDP receiver receiving 293 clock messages and 3 nonempty LiDAR clouds.
The bridge recorded 97 reverse canary forwards and confirmed canary reception in the
TCP domain. It forwarded messages on all 14 configured simulator sensor/feedback routes;
only clock/LiDAR payload delivery was independently checked downstream. Vehicle-command
forwarding was disabled. The bridge stopped cleanly; the test player was stopped by the
check. Firewall policy was unchanged. Evidence:
[report](../artifacts/phase1/autoware-bridge-20261101T044127519193Z/report.json),
[bridge](../artifacts/phase1/autoware-bridge-20261101T044127519193Z/bridge.json).
This does not prove Windows receipt of vehicle commands, sustained bridge performance,
the full Autoware deployment or a driving baseline. The candidate headless Autoware
launcher remains unexecuted. No agent terminal commands were run. Phase 1 stays ACTIVE;
see [transport instructions](../config/dds/README.md).

**Unified setup entry point:** `python setup.py` now orchestrates the implemented Windows/WSL
setup from VS Code PowerShell. `--plan` previews stages; `--only` runs one stage;
`--from-stage` resumes explicitly. Per-run command logs and stage states are saved under
`artifacts/setup/`. This is an entry point for existing helpers, not a self-contained replacement
for the repository or completion of sustained Autoware/driving integration. Unity account/license
activation and WSL installation remain manual prerequisites.

**Progress visibility preference:** show the active task and terminal progress during
background setup/build work. Run those commands through `setup.py`; the user can keep
`python setup.py --watch` open in VS Code PowerShell. Stage bars, elapsed time, output age,
current command and logs are available through per-run `progress.json` and the latest-run
pointer. The bar measures completed stages; Unity/Docker inner progress is their live output.

### Earlier setup snapshots (historical)

**Current update:** user selected the already installed 6000.6.7f1 instead of older
Editors. The build helper and runbook now target that version. A visible Unity build
attempt started under `artifacts/phase1/windows-build-20261031T194045Z`; package upgrades
are underway. The earlier 6000.0.58f2 recommendation is superseded. No Windows player
has been verified yet; compilation and API compatibility may require migration work.

The first Unity 6.6 compilation reported eight obsolete `GetInstanceID()` calls in the
RGL plugin. A recorded compatibility patch replaces them with `GetEntityId()` in the
isolated Windows checkout. Retry `windows-build-20261031T195228Z` is in Configure;
success has not been established. License entitlement resolution was confirmed in the log.

Next: inspect import/compilation results from `host/build-windows-awsim.ps1` in the visible terminal,
inspect import/build logs, then verify native graphics and Windows-to-WSL DDS before
starting Autoware. Phase 1 remains ACTIVE. Phase 2 offline contracts are ready independently.
The 6.6 upgrade is untested for AWSIM; no compatibility success is claimed.

**Latest verified status:** pinned `driveguard-dev:latest` image build completed successfully
at approximately 00:30 EDT on 2026-10-27 (exit 0). Build checks passed for Autoware,
both patches, ROS Humble, CUDA, CenterPoint v3.0, AWSIM, map and DDS configuration.
P1-02 remains ACTIVE because container startup, graphics, inference and the live simulator
route have not yet been verified. Next: start the container and perform runtime preflight.

**Runtime update (2026-10-27):** container startup and GPU/DDS/X preflight passed.
AWSIM launch failed its graphics gate: Vulkan found only `llvmpipe`, selected no physical
device and fell back to OpenGL with unsupported shaders. No simulator node or LiDAR
topic was observed. Autoware was not launched against this empty sensor graph. Evidence:
[Unity log](../artifacts/phase1/runtime-20261027T102702Z/Player.log) and
[ROS manifest](../artifacts/phase1/runtime-20261027T102702Z/ros/manifest.json).
Next local path under consideration: Windows-native AWSIM build from pinned source;
official v2.0.1 release assets contain no Windows executable download. Unity setup/user
choice is pending. Do not classify the failure as a demonstrated VRAM exhaustion.

**Windows-native preparation update:** user selected this path on 2026-10-27. Source
v2.0.1 is cloned at `9e55528131a1df8de703d997518251491cb4adf6`; Unity Hub is installed,
and the official Shinjuku Unity package is downloaded with its published SHA-256 verified.
Visible-terminal source/asset/build helpers and the URP Editor helper are prepared; see
[Windows runbook](windows-awsim.md). PowerShell syntax checks pass. Unity Editor
6000.0.34f1 installation/license activation is pending user account setup; the Editor was
not found at its default path. C# helper compilation and Windows player build are untested.
Windows/WSL DDS configuration remains a later runtime gate.

**Current direction:** user requested deeper WSL graphics investigation instead of waiting
for Unity activation. Accelerated RTX 4050 OpenGL now works in an isolated probe with
corrected WSLg mounts, but hardware Vulkan remains absent. Existing AWSIM binary explicitly
rejects forced OpenGL because it was not built with that backend (probe exit 139).
Mesa Dozen compiled successfully in isolation, but both default and legacy D3D12
device-creation probes failed with `VK_ERROR_INITIALIZATION_FAILED` (exit 1). These
initial tests used WSL 2.6.3.0 / WSLg 1.0.71; the approved update and retest results
are recorded below.
See [graphics investigation](wsl-graphics-investigation.md) for commands and evidence.

**Post-update result:** user approved WSL update/restart; completed in a visible terminal.
WSL is now 3.0.3.0, kernel 6.18.54.1-1 and WSLg 1.0.79. Container prerequisites were
restored. Default and legacy Mesa Dozen probes still fail Vulkan device initialization
(both exit 1). Phase 1 rendering remains unresolved; updating WSL did not fix it.

**Working preference:** execute future setup/build steps in a visible terminal, show the
exact command and explain its purpose. Follow the active build log rather than duplicating
the build; see [terminal workflow](local-to-cloud.md#terminal-workflow).
Use VS Code's integrated PowerShell terminal for future command execution and progress,
per the user's latest preference; do not open separate PowerShell windows.

**Execution decision (2026-10-26): local WSL development first, cloud later.** The user
approved proceeding on this laptop. Earlier reference-profile shortfalls are measurements,
not a hard implementation gate. See [local-to-cloud plan](local-to-cloud.md). Install and
verify container tooling, then attempt the unchanged pinned stack with reduced build
parallelism. Phase 1 still requires actual baseline evidence before closure.

This is the working task and status record for the semester MVP. Use the
[implementation plan](implementation-plan.md) for architecture and design rationale and
[requirements alignment](phase2-alignment.md) for the existing report-to-code mapping.
Scope: AWSIM, two explicitly selected Autoware configurations, baseline routes, three
sensor faults, independent scoring, saved results, comparison, and reproducible handoff.
No delivery deadline or task owners have been supplied; estimates below are planning
estimates, not commitments. Report alignment is inherited from the existing alignment
document; the source PDF was not independently reviewed for this tracker.

## Current state

**Current focus: Phase 1 host qualification, per user request; Phase 0 is complete on the local Windows host.** Phase 1 host
qualification can proceed alongside Phase 2 offline development. Live integration must
wait for the Phase 1 interface and baseline gate.

| Area | Observed state | Evidence / remaining verification |
| --- | --- | --- |
| Environment | Image built and container preflight passed; simulator unverified | WSL graphics experiments failed; Windows source build preparation is ready |
| Scenario parsing | Implemented; existing tests pass | `scenario.py`, parser tests, one example YAML; no schema version or verified map poses |
| Evaluation | Implemented as pure logic; existing tests pass | `evaluator.py` and evaluator tests; no live evidence source |
| Python tooling | Local baseline verified | Pinned direct dev dependencies, Ruff and 22 tests pass in `.venv` on Python 3.13.5; Python 3.10 remains unverified |
| Package installation | Local wheel verified | Added ament marker and scenario package data; wheel imports and loads installed YAML outside checkout via `scripts/check.py` |
| ROS execution / relay / monitor | Pending | No implementation found in the reviewed source tree |
| Results / comparison / CI | Pending | No result store, report command, comparator, or CI workflow found |
| Planning | Initial tracker complete | Architecture plan and alignment already exist; this file adds executable task sequencing |

There is no verified end-to-end run yet. Existing source and documentation were already
modified/untracked at review time; preserve that work. Do not infer runtime readiness
from the existence of setup scripts or passing offline tests.

## Tracking rules

Statuses: `TODO`, `READY`, `ACTIVE`, `BLOCKED`, `VERIFY`, `DONE`.
`VERIFY` means implementation exists but its acceptance evidence is incomplete.
Tasks default to owner **unassigned** until someone claims them. Set an owner and start
date when moving to `ACTIVE`; keep one main implementation task active at a time.

A task is `DONE` only when its acceptance condition is met and evidence is linked in the
execution log. Record the command, environment, commit when available, result, and artifact
path. Never commit secrets, large bags, downloaded models, or generated simulator assets.
Update this file after each work session: task status, evidence, blockers, and next action.
If a gate fails, create a follow-up task and leave the phase open. Do not replace failed or
unverified checks with an assumed pass. Use `N/A` for inapplicable metrics rather than zero.

## Phase roadmap

| Phase | Outcome / exit gate | Dependency | Initial state | Rough focused effort |
| --- | --- | --- | --- | --- |
| 0 | Reproducible local tests and install | None | DONE (Windows/Python 3.13.5) | 1–2 days |
| 1 | Qualified GPU host, recorded interfaces, manual baseline | Local container setup and live evidence | ACTIVE; local Docker/GPU smoke passed | 2–4 days plus setup/access time |
| 2 | Versioned offline contracts and durable results | Phase 0 | TODO | 3–5 days |
| 3 | One-command automated baseline with saved result | Phases 1–2 | TODO | 4–7 days |
| 4 | Measured, recoverable GNSS loss, delay, and LiDAR dropout | Phase 3 | TODO | 4–7 days |
| 5 | Correct scoring, abort, timeout, and complete artifacts | Phases 3–4 | TODO | 3–5 days |
| 6 | Comparable two-configuration results and repeatability evidence | Phase 5 and selected configurations | TODO | 3–5 days |
| 7 | CI, release qualification, and second-operator handoff | Phase 6; fast CI can start after Phase 0 | TODO | 2–4 days |

Effort excludes infrastructure queues and simulator debugging. Set calendar dates only
after host availability and the course deadline are known. The implementation plan's M0
maps to Phases 0–1, M1 to Phase 2, and M2–M6 to Phases 3–7.

## Phase 0 — Local baseline and packaging

| ID | Task and acceptance condition | Status | Depends on |
| --- | --- | --- | --- |
| P0-01 | Document supported development Python and create a reproducible dependency/bootstrap command; install pytest and PyYAML in the chosen environment | DONE | — |
| P0-02 | Run all existing scenario/evaluator tests; record actual count and failures before changing behavior | DONE | P0-01 |
| P0-03 | Add the missing ament resource marker, install scenario data, and verify installation from an isolated environment outside the source directory | DONE | P0-02 |
| P0-04 | Establish one documented offline check command and lint configuration; fix reported issues and verify on the supported Python version | DONE | P0-03 |
| P0-05 | Record baseline checks, source revision, and unresolved issues here; reconcile stale status claims in existing docs | DONE | P0-04 |

Gate: a fresh development environment can install the core package, find its scenario data,
and run its tests using documented commands, without ROS or AWSIM.

Owner for P0-01 through P0-05: Codex; started/completed 2026-10-24. Local gate passed.
The temporary wheel environment reuses installed dependencies but asserts that the core
module comes from its own wheel installation. Full dependency isolation and Python 3.10
qualification remain follow-ups in CI / the supported Ubuntu environment.

## Phase 1 — Host, configuration decisions, and live interfaces

| ID | Task and acceptance condition | Status | Depends on |
| --- | --- | --- | --- |
| P1-01 | Select execution host; record OS, GPU/VRAM, RAM, free disk, Docker and NVIDIA checks | DONE (local WSL selected; runtime capacity still to measure) | Host access |
| P1-02 | Build pinned container and launch AWSIM/Autoware; retain build/launch logs and software identities | DONE (bounded launch/identities retained; driving capacity not implied) | P1-01 |
| P1-03 | Define configuration A/B, exact changed parameter(s), configuration hashes, and comparison hypothesis with the team | DONE (selection delegated by user; runtime application pending) | Team decision |
| P1-04 | Capture topic/service/message types, QoS, frames, units, clock behavior, and AD API commands in `docs/runtime-interfaces.md` | DONE ([acceptance](p1-04-acceptance.md); known timing/availability limits retained) | P1-02 |
| P1-05 | Verify independent simulator pose, speed, collision, and route evidence; document unavailable signals and the resolution before scoring | DONE (bounded independent producer qualification; see p1-05-acceptance.md) | P1-04 DONE |
| P1-06 | Verify map start/goal, initialize localization, set route, engage and finish one manual baseline; save commands and evidence | DONE (guarded 13.37 m baseline completed; independent goal dwell, STOP and cleanup passed) | P1-04, P1-05 |
| P1-07 | Identify sensor publisher/subscriber paths and remaps; prove all intended traffic can pass through a relay with no bypass | DONE (live pass-through and no-bypass verification passed in the camera-excluded/empty-road profile; latency budget agreement pending) | P1-06 |

Gate: repeatable manual baseline, usable ground truth, and reviewed interface map. Treat
Windows as the current editing host; do not assume WSL/GPU compatibility has been proven.

P1-01 owner: Codex; started 2026-10-24. Local inspection found RTX 4050 Laptop GPU
with 6141 MiB VRAM (below the 8 GB requirement), Windows 11 Home and a stopped
Ubuntu-22.04 WSL2 distribution. Docker is absent from the Windows PATH; WSL Docker
has not been checked. No supported execution host is selected yet. Do not mark P1-01
complete from this inspection. See [Phase 1 runbook](phase1-runbook.md) for the steps,
[interface worksheet](runtime-interfaces.md) for static facts versus live unknowns, and
`scripts/collect_phase1.py` for read-only evidence capture. P1-02 through P1-07 remain
unverified; preparing tools and worksheets does not satisfy their live acceptance gates.

Follow-up inspection started WSL: Ubuntu 22.04.5, Python 3.10.12, ~7.5 GiB RAM,
2 GiB swap, GPU visible, WSLg X connection successful. Docker/ROS/Autoware/AWSIM were
not discovered; multicast and receive-buffer prerequisites are unmet. See
[host qualification](host-qualification.md). The local machine does not meet the reference
profile; no build was started. User delegated configuration choice: P1-03 owner Codex,
completed 2026-10-24. Selected `comfortable_stop_enabled` versus
`comfortable_stop_disabled`, one MRM eligibility flag difference; files, source references,
hypothesis and hashes are in [config/autoware](../config/autoware/README.md). All remaining
P1-02/P1-04–P1-07 gates still require live execution.

## Phase 2 — Offline contracts, evaluation, and result storage

| ID | Task and acceptance condition | Status | Depends on |
| --- | --- | --- | --- |
| P2-01 | Version scenario schema; define seed, clock domain, run start, baseline semantics and configuration identity; reject unsupported versions | READY | Phase 0 |
| P2-02 | Version result schema covering provenance, requested/actual faults, units, metrics, evidence quality, outcome, explanation and artifacts | TODO | P2-01 |
| P2-03 | Audit evaluator edge cases: non-finite values, ordering, missing coverage, gaps, activation boundaries, stop-duration boundaries and abort precedence; add behavior-based tests and fix defects | TODO | P2-01 |
| P2-04 | Implement deterministic serialization and schema validation; atomic per-run writes; test interrupted writes and round trips | TODO | P2-02, P2-03 |
| P2-05 | Add scenario validation and offline evaluation CLI with useful errors and exit codes; exercise installed commands | TODO | P2-04 |
| P2-06 | Add baseline and three fault fixtures; distinguish illustrative coordinates from validated executable scenarios | TODO | P2-05 |

Gate: offline fixtures produce schema-valid, reproducible results; bad evidence is invalid;
abort remains aborted; baseline fault metrics are N/A. No ROS imports required by core.

## Phase 3 — Automated baseline

| ID | Task and acceptance condition | Status | Depends on |
| --- | --- | --- | --- |
| P3-01 | Implement runner state machine with bounded readiness, start, run, finalization, error and abort transitions; test transitions offline | TODO | Phase 2 |
| P3-02 | Implement configuration-isolated AD API adapter for initialization, route, operation mode, engagement and readiness | TODO | Phase 1, P3-01 |
| P3-03 | Implement evidence monitor using confirmed simulator sources; keep stack diagnostics supplemental; detect missing/stale data and clock resets | TODO | Phase 1, Phase 2 |
| P3-04 | Add ROS packages, launch/config wiring and run CLI; assign unique run directory and persist result/provenance | TODO | P3-02, P3-03 |
| P3-05 | Run validated baseline through one command; repeat after reset and confirm no manual internal coordination is required | TODO | P3-04 |

Gate: route setup through scored JSON completes automatically without fault injection.
Cleanup, timeouts, and invalid-result handling must exist before live fault experiments.

## Phase 4 — Sensor fault relay

| ID | Task and acceptance condition | Status | Depends on |
| --- | --- | --- | --- |
| P4-01 | Build pass-through relay with confirmed message types/QoS/remaps and target allowlist; measure latency and verify no bypass | TODO | Phase 3, P1-07 |
| P4-02 | Implement GNSS loss; verify downstream suppression and restoration | TODO | P4-01 |
| P4-03 | Implement message delay with bounded queue, overflow policy, ordering and shutdown cleanup; measure delivered delay | TODO | P4-02 |
| P4-04 | Implement LiDAR dropout; profile throughput and memory; use C++ only if measurements justify it | TODO | P4-03 |
| P4-05 | Record requested versus actual affected-message onset/end; distinguish no-message/no-activation from successful injection | TODO | P4-02, P4-03, P4-04 |
| P4-06 | Exercise cancel, node failure, timeout, and next-run recovery; demonstrate restored traffic with no stale delayed messages | TODO | P4-05 |

Gate: all three faults measurably affect the intended downstream stream and restore it.
Measure the provisional activation error target of <=100 ms and agree a pass-through
latency budget before claiming timing acceptance. Never command a stop to make a fault pass.

## Phase 5 — Scoring and failure recovery qualification

| ID | Task and acceptance condition | Status | Depends on |
| --- | --- | --- | --- |
| P5-01 | Calibrate speed/duration/distance/time/gap thresholds from baseline and fault traces; record rationale and version criteria | TODO | Phase 4 |
| P5-02 | Connect monitor and actual fault evidence to evaluator; verify known pass, fail and invalid cases with saved traces | TODO | P5-01 |
| P5-03 | Qualify operator abort; separately record request, command delivery and observed vehicle state; result must remain aborted | TODO | P5-02 |
| P5-04 | Qualify watchdog, node death, simulator disconnect and result-write failure; clean up faults and preserve explicit failure evidence | TODO | P5-03 |
| P5-05 | Capture rosbag/logs, manifest and human-readable scorecard; check paths, units and provenance in every result | TODO | P5-04 |
| P5-06 | Run recovery matrix and a clean subsequent baseline without rebuilding the environment | TODO | P5-05 |

Gate: passed, failed, invalid, timeout and operator-abort paths are distinguishable and
auditable. Timeout is a lifecycle reason; document whether available evidence supports a
failed verdict or requires invalid, rather than adding an ambiguous fifth outcome.

## Phase 6 — Configuration comparison and repeatability

| ID | Task and acceptance condition | Status | Depends on |
| --- | --- | --- | --- |
| P6-01 | Implement comparison contract: same scenario/seed/fault/criteria and environment, with only declared A/B configuration changes allowed | TODO | Phase 5, P1-03 |
| P6-02 | Reject or visibly flag non-comparable runs; test mismatched pins, hashes, clocks, missing evidence and configurations | TODO | P6-01 |
| P6-03 | Produce A/B scorecard/export for baseline and each fault on the validated route(s) | TODO | P6-02 |
| P6-04 | Define the repeatability statistic and near-zero/N/A handling before running; perform five identical runs per selected qualification condition | TODO | P6-03 |
| P6-05 | Review verdict agreement and provisional <=5% metric variability; retain all runs and explain failures or approve revised thresholds | TODO | P6-04 |

Gate: side-by-side comparable evidence exists for both configurations; repeatability is
measured with a stated formula, not claimed from one successful demonstration.

## Phase 7 — CI, release, and handoff

| ID | Task and acceptance condition | Status | Depends on |
| --- | --- | --- | --- |
| P7-01 | Add PR CI for package install, unit tests, lint/static checks and contract fixtures; publish check results | TODO | Phase 0; extend through Phase 2 |
| P7-02 | Qualify a self-hosted GPU runner and pinned simulator smoke job; retain results/logs with safe runner access controls | TODO | Phase 5, runner access |
| P7-03 | Schedule baseline/fault qualification matrix with artifact retention and software/configuration identities | TODO | Phase 6, P7-02 |
| P7-04 | Finish setup, execution, scenario authoring, report interpretation and recovery documentation | TODO | Phase 6 |
| P7-05 | Have a second operator reproduce a run on another supported machine; resolve setup/documentation defects | TODO | P7-04 |
| P7-06 | Create release manifest and demonstration checklist; link acceptance evidence and document remaining limitations | TODO | P7-01, P7-03, P7-05 |

Gate: another team member can reproduce the workflow, CI evidence is retained, and each MVP
requirement has implementation plus verification evidence linked from the alignment document.

## Decisions and blockers

| ID | Decision / missing input | Needed before | Current handling |
| --- | --- | --- | --- |
| D-01 | GPU execution host and access | P1-01 | Resolved 2026-10-26: use local Ubuntu WSL first; measure real limits, migrate to cloud later |
| D-02 | Exact A/B configurations and intended difference | P1-03 / comparison | Resolved under user delegation: MRM comfortable stop enabled/disabled. Runtime overlay and effective-parameter verification pending |
| D-03 | Course deadline, team owners, available hours | Calendar commitments | Use dependency order and effort ranges |
| D-04 | Actual interfaces, clock, collision/route evidence | Live implementation | Discover on pinned environment |
| D-05 | Calibrated thresholds, relay budget, variability statistic | Qualification | Existing 100 ms / 5% targets remain provisional |
| D-06 | Self-hosted GPU CI host and retention capacity | P7-02 | Fast CI can proceed independently |
| D-07 | Windows/WSL firewall policy | Local DDS transport | User explicitly requires firewall unchanged (2026-10-31). Localhost TCP clock/LiDAR test passed; no firewall helper -Apply authorized or executed |

## Next work session

1. Review Phase 1 closure: every P1 task is DONE in the documented camera-excluded/empty-road
   profile; keep the full camera/recognition profile and sustained-driving caveats explicit.
2. Agree the pass-through latency budget (D-05) from the measured relay evidence
   (worst-case 0.108 s PointCloud2 enqueue-to-publish under load) before Phase 4 work.
3. Continue P2-01 offline contracts (READY); migrate to cloud after local development.
4. Do not infer live-fault qualification from the pass-through proof; Phase 4 gates remain open.

## Execution log

| Date | Task / action | Result / evidence | Next action |
| --- | --- | --- | --- |
| 2026-10-24 | Repository and plan review; create tracking baseline | Reviewed source, package metadata, tests, setup/launch structure and existing planning docs; no runtime success inferred | P0-01 |
| 2026-10-24 | Attempt existing tests | `python -m pytest src/driveguard_core/test -q` and `.venv\\Scripts\\python.exe -m pytest src/driveguard_core/test -q` both fail: `No module named pytest` | Bootstrap dependencies, rerun and record actual test count |

Append future work here with task IDs and artifact links. Keep historical failures; add
their resolution as a later entry so the project state remains auditable.

| Date | Task / action | Result / evidence | Next action |
| --- | --- | --- | --- |
| 2026-11-03 | P1-07 live proof, Copilot | `relay-passthrough` stage passed in `autoware-bridge-20261103T185014830363Z`: five targets crossed the relay (2,035+ LiDAR, 204 GNSS, 6,116 IMU), clean relay drain, 64-topic capture passed the relayed no-bypass check with zero failures; worst relay time 0.108 s | Agree D-05 latency budget; continue P2-01 |
| 2026-11-03 | P1-07, Copilot | Froze relay inventory from the P1-06 endpoint capture; added bridge `local_topic` support, relay routes variant, byte-identical `sensor_relay.py` and `check_relay_no_bypass.py`. Retained capture passes `direct` and fails `relayed` with five bypass findings (`p107-direct-baseline-20261103.json`); Ruff and 15 tests pass | Live pass-through run with relay wiring and `relayed`-mode capture |
| 2026-11-03 | P1-06, Codex | Guarded route baseline passed in `autoware-bridge-20261103T155142313217Z`: 13.318 m displacement, 2.061 m/s peak, independent two-second goal dwell, STOP at 0.0 m/s, cap cleared, clean bridge/AWSIM shutdown | P1-07 relay and no-bypass proof |
| 2026-10-24 | P0-01 / P0-02, Codex | Installed development tools; baseline: 22 passed. Initial temporary-file test hit sandbox permissions, then passed with approved access | Package verification |
| 2026-10-24 | P0-03 / P0-04, Codex | `.venv\\Scripts\\python.exe scripts/check.py`: Ruff passed, 22 tests passed, wheel built/installed; installed module path, ament marker, metadata and YAML verified | P2-01 |
| 2026-10-24 | P0-05, Codex | Updated tracker and README. Source baseline `9321f3a` plus uncommitted workspace changes; verification is Windows/Python 3.13.5 only | Ubuntu/Python 3.10 qualification and Phase 1 host access |
| 2026-10-24 | P1-01 inspection and preparation, Codex | Windows hardware/WSL queries: RTX 4050 Laptop, 6141 MiB, driver 581.32, ~15.5 GiB usable RAM; Ubuntu-22.04 WSL2 stopped. Added read-only collector, runtime interface worksheet and baseline runbook | Select supported execution host; do not claim live baseline |
| 2026-10-24 | P1-01 collector verification, Codex | [Local manifest](../artifacts/phase1/windows-host-2026-10-24/manifest.json): eight checks, three missing Docker commands, 480.5 GiB free on checkout filesystem. Ruff and `git diff --check` passed; ROS collector not yet exercised | Host selection and live validation |
| 2026-10-24 | P1-01 WSL qualification, Codex | [WSL manifest](../artifacts/phase1/wsl-host-2026-10-24/manifest.json), GPU enumeration and X display passed; Docker missing, insufficient reference VRAM/RAM. [Qualification report](host-qualification.md) | Decide supported host versus experimental reduced-resource path |
| 2026-10-24 | P1-03, Codex | Verified pinned upstream default/schema and launch wiring; saved two MRM profiles and hashes. Parsed YAML confirms only `use_comfortable_stop` differs; Ruff and whitespace checks pass. Upstream schema/default discrepancy recorded | Runtime overlay and effective parameter verification on execution host |
| 2026-10-26 | Local-first decision / P1-01, Codex | User selected local development then cloud. Official Autoware guidance treats hardware figures as general recommendations; reference-profile shortfall is not an eligibility block | Measure actual behavior |
| 2026-10-26 | P1-01 container prerequisites, Codex | Installed official Docker Engine/Compose and NVIDIA Container Toolkit in WSL; daemon started. `docker run --rm --gpus all ubuntu:22.04 nvidia-smi ...` detected RTX 4050, 6141 MiB, driver 581.32. Ubuntu image digest `sha256:0a9887931b0e38af2e3487ed39e29436b0535c4f3f52e57745baaf79d1898956` | P1-02 pinned build and graphics/inference validation |
| 2026-10-26 | P1-02 build preparation, Codex | Added low-concurrency Compose override (2 workers / 2 compiler jobs), configurable build arguments, Docker context exclusions, and logged local build command. Bash syntax and Compose validation passed | Pinned image build |
| 2026-10-26 | P1-02 first build attempt, Codex | Reached apt dependency installation; WSL terminated the service-only attempt. `local-build-20261026T231722Z.log` is incomplete; its old zero `.exit` is not a successful build. Added TERM/INT exit handling and restarted using a persistent hidden `wsl.exe` process | Inspect newest log; require completed image before claiming success |
| 2026-10-26 | P1-02 build failure and repair, Codex | Persistent retry exited 1 in `install.sh clone`: CRLF made Bash reject `pipefail`. Normalized shell/pin/patch inputs to LF and added `.gitattributes`; Bash syntax, Ruff and whitespace checks passed | Cached rebuild resumed |
| 2026-10-26 | P1-02 resumed build, Codex | Hidden WSL process PID 45940 was running at verification. Build passed the prior Bash failure and reached cloning Autoware at the pinned commit. Newest timestamped `artifacts/phase1/local-build-*.log` is the active evidence; image/runtime not complete | Wait for completion or concrete failure, then validate image and simulator |
| 2026-10-27 | P1-02 image build completed, Codex | [Build log](../artifacts/phase1/local-build-20261026T232433Z.log) ends with `Image driveguard-dev:latest Built`; matching `.exit` is 0. Final build checks passed. Exported manifest list `sha256:3dc98b1d24ebc332aec89dcc202e356721c64c5cb1ff3e7e31e22c28ad9f0e84`. Completion observed ~00:30 EDT | Visible-terminal container startup, graphics/DDS preflight, then AWSIM and Autoware baseline |
| 2026-10-27 | P1-02 runtime attempt, Codex | Visible terminals ran host setup and AWSIM. Container up; GPU, DDS multicast, receive buffers and X reachability passed. Unity Vulkan initialization could not select GPU; software OpenGL fallback produced shader failures. ROS graph had only parameter/log topics, no simulator node/LiDAR; evidence saved under `runtime-20261027T102702Z`. Failed simulator stop requested after capture; container retained | Resolve simulator rendering locally; Windows-native pinned-source build or continue offline development |
| 2026-10-27 | P1-02 Windows source preparation, Codex | User selected Windows-native AWSIM. Cloned exact v2.0.1 source; source plugins include Windows ROS/LiDAR libraries; installed Unity Hub 3.22.4.65535. Downloaded 1,474,063,052-byte Shinjuku Unity package; SHA-256 `fa1be2383899505ccfb4f966e10ce391b0f6ff122fa2cc13ded33874e7d359c9` matches official asset metadata. Prepared build helper and syntax-checked three PowerShell scripts | User activates Unity and installs Editor 6000.0.34f1; then run build and verify actual result |
| 2026-10-27 | P1-02 deeper WSL investigation, Codex | Host and disposable-container GL probes show accelerated NVIDIA OpenGL when selecting D3D12 and forwarding WSL libraries. Hardware Vulkan remains missing. Bounded AWSIM GL probe confirms executable lacks OpenGL backend and exits 139; logs retained | Isolated Mesa Dozen driver probe; no Unity activation/cloud required for this investigation |
| 2026-10-27 | P1-02 Mesa Dozen tests, Codex | Mesa 26.2.2 and DirectX-Headers v1.619.1 compiled. Vulkan probe failed device creation (exit 1); one-line isolated legacy-factory test also failed. No host driver replaced or reference image changed. Bash syntax checks passed | Pending user approval for official WSL update/restart and retest; runtime qualification remains open |
| 2026-10-27 | P1-02 approved WSL update/retest, Codex | WSL updated 2.6.3.0 -> 3.0.3.0, kernel -> 6.18.54.1-1, WSLg -> 1.0.79. Restart completed and host/container prerequisites restored. Post-update default and legacy Vulkan probes both exit 1 with `VK_ERROR_INITIALIZATION_FAILED`; evidence in `driveguard-dozen-probe-20261027T214053Z.log` and `driveguard-dozen-legacy-probe-20261027T214059Z.log` | Rendering gate remains open; do not claim simulator readiness |
| 2026-10-31 | Recap and Unity security correction, Codex | Checked installed Editors: 6000.6.7f1 present, 6000.0.58f2 absent at standard location. Updated Windows scripts/runbook to require the CVE-2025-59489 patched 6.0 release and record upstream-vs-build Editor versions. PowerShell syntax and whitespace checks passed; opened exact patched-version installer | User completes patched Editor installation/activation; then run visible Windows build and inspect results |
| 2026-10-31 | User-selected Unity 6.6 build, Codex | Updated helpers to installed 6000.6.7f1; license entitlement resolved. First visible attempt failed C# compilation on eight obsolete RGL object-ID calls. Saved dependency migration snapshot and compatibility patch, corrected stale-lock handling, and started visible retry `windows-build-20261031T195228Z` | Inspect retry compilation/map import, then player build; no Windows runtime success yet |
| 2026-10-31 | Windows build and bounded startup, Codex | Fixed typed EntityId migration, Mono2x enum, missing map import, manifest collision and migration capture. ImportMap/Configure/Build passed in windows-build-20261031T201114Z; Win64 URP executable produced. 60-second Cyclone DDS startup check passed in windows-runtime-20261031T202909Z; RTX 4050 Direct3D 12, RGL and ROS 2 initialized. Test players stopped. | Configure Windows/WSL DDS, verify live topics/QoS/clock, then manual Autoware baseline; P1-02 remains ACTIVE |
| 2026-10-31 | Unified Python setup entry, Codex | Added root setup.py with staged command streaming, per-run state/logs, explicit resume and single-stage execution. Plan/lint passed; checks stage passed all 22 tests plus installed-wheel/ament/scenario validation outside sandbox after Windows Temp access was blocked. Unity prerequisite stage passed. Existing large builds were not repeated. | Use python setup.py --plan or --from-stage; remaining DDS/live baseline work is not automated |
| 2026-10-31 | Windows/WSL DDS, Codex | Added watched dds setup stage and bounded native ROS receiver. Fixed Linux Docker path conversion, WSL direct execution and Windows DDS configuration path handling. UDP did not pass; user declined firewall changes. Localhost TCP passed in windows-wsl-dds-20261031T212537381265Z: advancing clock (161 samples), 3 nonempty LiDAR clouds, 26 topics/13 services. Test processes stopped; audit found no DriveGuard firewall rules and original blocks still enabled. | Sustained sensor qualification and compatible multi-process Autoware transport/launch before manual baseline |
