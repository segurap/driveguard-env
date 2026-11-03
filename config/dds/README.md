# Windows AWSIM / Linux Autoware transport

The verified simulator connection uses TCP domain 42 over WSL localhost forwarding.
Autoware's many processes cannot all bind the receiver's TCP port 19542. The candidate
adapter therefore connects that domain to private loopback UDP domain 43:

```text
Windows AWSIM (TCP 42, outbound localhost connection)
                       |
         WSL transport adapter (TCP 42 <-> UDP 43)
                       |
       Independent Linux / Autoware processes (UDP 43)
```

No firewall change, WSL restart, image rebuild or upstream launch edit is required by
this design. The user-run bridge check has passed; the full Autoware deployment remains
unverified. Its source uses
separate [ROS Humble contexts with explicit domain IDs](https://github.com/ros2/rclpy/blob/humble/rclpy/rclpy/context.py).
Each context has its own executor. Their DDS configuration is supplied as a list of two
domain-specific XML files. That configuration still requires validation with the installed RMW.

`windows-bridge-routes.json` declares 14 simulator-to-local routes and 5 command routes.
Names/types and sensor/feedback publisher reliability/depth match the captured simulator
graph. All payloads, timestamps and frame IDs are forwarded without intentional changes.
Unlisted topics/services/actions are not forwarded. This is a transport adapter, not the
fault-injection relay or independent simulator ground-truth implementation.

`autoware-local.xml` selects loopback UDP, domain 43, automatic participant indices and
unicast loopback discovery. This avoids requiring multicast for this candidate transport.
Do not source `autoware_common.sh` afterward: it overwrites the DDS configuration with
the old loopback reference file.

## First gate: separate-process bridge check

In VS Code PowerShell from the repository root:

```powershell
.\.venv\Scripts\python.exe -m ruff check .
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe setup.py --only autoware-bridge
}
```

The check resolves the installed Autoware message schemas, initializes the two bridge
domains, and starts two independent UDP receiver processes. Both must receive advancing
clock and nonempty LiDAR from `driveguard_bridge_local`. A harmless String canary must
also travel from one UDP receiver into the TCP domain and be observed there. That canary
does not prove Windows consumption of vehicle commands. No vehicle commands are
forwarded during the test; Autoware is not launched. The player and owned bridge/receiver
processes are stopped afterward. Logs, input hashes and reports are retained under
`artifacts/phase1/autoware-bridge-<timestamp>/`.

A pass demonstrates this small multi-process transport topology, not the entire Autoware
deployment, every route's delivery, message-schema compatibility for control, end-to-end
latency, or a driving baseline. `max_publish_call_seconds` measures a local publish call,
not end-to-end transport latency. Qualify performance and resource use separately.

Verified user-run capture: `autoware-bridge-20261101T044127519193Z`. Both UDP receiver
reports passed, each with 293 clock messages and 3 nonempty LiDAR clouds. Effective
bridge domains were [42, 43]; the reverse canary was received in the TCP domain (97
forwards recorded). Vehicle commands were disabled. The bridge stopped cleanly and the
test player was stopped. All 14 sensor/feedback routes had bridge forward counts, but
independent payload delivery was checked only for clock/LiDAR.

## Prepared Autoware launcher

`scripts/launch/autoware_windows_tcp.sh` is a candidate launcher for a future persistent
session. It uses domain 43, checks fresh clock/LiDAR data, and launches without RViz or a
Linux AWSIM process requirement. It requires `DRIVEGUARD_SESSION_DIR`, a fresh running
bridge with `--enable-commands`, and matching process/heartbeat evidence. It deliberately
rejects an exited or receive-only bounded test session.

The bridge check has passed. The next prepared gate owns the session lifecycle and invokes
this launcher; do not launch it independently against an exited test directory. A/B MRM
profile overlays are still pending and are not applied by this launcher.

## Next gate: bounded Autoware startup (prepared, not executed)

**Latest result supersedes this preparation snapshot:** the user-run startup failed in
`autoware-bridge-20261101T053547640273Z`. It reached 164 nodes with live inputs, but
Velodyne sensor configuration failed and `pointcloud_container` later exited -9 amid
exhausted WSL RAM/swap. Kernel OOM confirmation and installed sensor-launch inspection
are needed before rerunning. The earlier transport checks remain passed.

Collect diagnostics and prepare an isolated candidate overlay from VS Code PowerShell
(does not start Autoware or activate the overlay):

```powershell
.\.venv\Scripts\python.exe -m ruff check .
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe setup.py --only autoware-diagnostics
}
```

The first diagnostic run, `autoware-diagnostics-20261101T054834180462Z`, had an absent optional
config folder and exported unresolved Linux symlinks. Its kernel log starts at a new boot
after the failed startup, so its zero OOM matches cannot exclude an earlier kill.
The collector now exports dereferenced regular launch/config files, records absent optional
folders, and requests the previous-boot kernel journal when retained.

`prepare_simulator_overlay.py` checks exact pinned source blob hashes, then prepares two
private package shares under the container session's `sensor-overlay/`. It omits the
Nebula hardware/packet decoder, retains four preprocessing components, and explicitly sets
the hardware-monitor include argument false. Setting `launch_driver=false` alone would
still create the decoder in this pinned include chain. The collector exports
`sensor-overlay.json` and both patched launch previews for review; it never activates them.
The installed source and packages, WSL limits and firewall settings remain unchanged.
These new changes await user lint/execution. A prepared overlay does not establish runtime
sensor correctness or resolve the separate memory-pressure failure.

After diagnostic review and memory mitigation, the startup command below prepares a fresh
overlay and prepends its prefix to `AMENT_PREFIX_PATH` after sourcing Autoware. Do not rerun
the full stack merely because overlay preparation passes.

```powershell
.\.venv\Scripts\python.exe -m ruff check .
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe setup.py --only autoware-startup
}
```

The default observation is 180 seconds. For a first launch that needs more TensorRT
initialization time, `--startup-seconds 300` requests five minutes. Preparation, input
readiness and shutdown add time beyond that observation window. Engine caches may be
created in the existing model volume. This attempts the pinned stack on the actual laptop;
it does not enforce generic VRAM/RAM recommendations or promise it will fit.

This mode first verifies the transport with two independent receivers, then launches Autoware
without RViz. The bridge's command routes are enabled, so idle/stop commands emitted by
the stack may reach AWSIM. The script does not request initialization, route setting or
engagement. Logs show node/input counts, recent stack output and GPU memory snapshots.

The supervisor observes new nodes in localization/perception/planning/control namespaces,
at least ten new graph nodes, advancing clock and fresh nonempty LiDAR at the end, and
absence of selected fatal startup log markers or early launcher exit. Its result is only
`startup_observed`: it does not certify ML engine readiness, localization, commands acted
upon by Windows, rate/drop/latency budgets, or driving readiness. Diagnostics and service
names remain available in the evidence for subsequent checks.

Owned Autoware descendants are recorded by PID and start ticks before scoped shutdown;
remaining live owned PIDs cause cleanup failure. Zombies are recorded separately.
The helper stops the stack, then bridge and player. It refuses an existing Autoware launcher
or pre-existing Autoware namespace nodes in domain 43. No unrelated process or container
is intentionally stopped. Snapshot-based process ownership is not a general service manager.

Evidence remains under `artifacts/phase1/autoware-bridge-<timestamp>/`:
`startup.json`, `autoware-stack.log`, `bridge.json`, receiver reports, native/player logs and
input hashes. Matched readers and forward counts are transport observations, not command
acknowledgements. The new startup code has not been executed/linted by the agent because
runtime commands must remain in the user's VS Code terminal.

## P1-04 timestamp boundary traces (implemented; execution pending)

The bounded Autoware startup now exports `bridge-timestamps.jsonl`,
`observer-timestamps.jsonl`, and `timestamp-analysis.json`. These trace only `/clock`
and raw IMU. The shared recorder/analysis is `scripts/timestamp_trace.py`; focused
ROS-free tests are in `scripts/test_timestamp_trace.py`. Both traces use unchanged
header stamps and SHA-256 fingerprints of serialized messages. Serialization uses
[ROS 2 Humble rclpy](https://github.com/ros2/rclpy/blob/humble/rclpy/rclpy/serialization.py).

Bridge rows record callback entry and publish start/return. Observer rows record callback
entry. The analyzer matches unique topic/stamp/frame/hash identities and compares
monotonic times only for the same Linux boot and session. It reports ambiguous and
unmatched samples rather than treating them as packet loss. Each writer caps its sample
rows at 200000; truncation, overflow or missing completion summaries make evidence partial.

Source and observer header ages use their independently received clock context. A large
source age localizes the problem to before or at the TCP-side callback, which still
includes simulator generation, Windows DDS, transport and receive-queue delay. It does
not isolate those upstream causes. Callback intervals exclude that ingress path and are
not end-to-end latency. Analysis never changes message data, QoS or startup acceptance.

Run in VS Code PowerShell:

```powershell
.\.venv\Scripts\python.exe -m ruff check .
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe -m unittest discover -s scripts -p test_timestamp_trace.py
}
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe setup.py --only autoware-startup --startup-seconds 180
}
```

## Next P1-04 check: sustained transport without Autoware (prepared)

```powershell
.\.venv\Scripts\python.exe -m ruff check .
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe setup.py --only autoware-transport-sustained --transport-seconds 180
}
```

Both independent receivers run the full observation window instead of exiting after
three clouds. Receiver 1 also traces raw IMU and clock; the same timestamp analyzer
exports results. No Autoware process is launched, vehicle-command forwarding remains
disabled, and the existing route configuration/QoS and source timestamps are retained.
The harness checks for an existing standard Autoware launcher and rejects Autoware
namespaces observed in the final receiver graphs. Keep the test session isolated.

The existing provisional 5-second clock/LiDAR liveness bounds apply, including receive
span, gaps, final silence, backward clock and clock stall checks. A TCP write abandonment
seen in the active player log also fails this mode; shutdown-induced errors are excluded.
IMU freshness is diagnostic only. Periodic memory/GPU samples and receiver counts appear
in the logs. Resource snapshot monotonic times use the Windows host clock; trace timing
uses the shared Linux boot clock. Do not compare those clock origins directly.

Review `report.json` (mode `bridge-sustained`), `receiver1.json`, `receiver2.json`,
`Player.log`, `bridge.json`, both JSONL traces and `timestamp-analysis.json` under the
new `artifacts/phase1/autoware-bridge-<timestamp>/` directory. Evidence export is attempted
on failure too. Removing Autoware also removes its DDS subscribers and reverse command
traffic, so this is a transport-only baseline, not a pure compute-load comparison or
proof of full-stack readiness. New mode awaits user validation.

## P1-04 loaded image-publication isolation (experimental; unvalidated)

Select this diagnostic explicitly; ordinary full/resume setup runs skip it unless
started directly at this stage. The normal bridge path remains the baseline.

```powershell
.\.venv\Scripts\python.exe -m ruff check .
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe -m unittest discover -s scripts -p test_camera_publish_worker.py
}
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe setup.py --only autoware-camera-isolation --startup-seconds 180
}
```

`camera_publish_worker.py` uses a spawned process for downstream Image publication,
not a thread: this avoids relying on interpreter-lock release in the
[Humble native publish path](https://github.com/ros2/rclpy/blob/humble/rclpy/src/rclpy/publisher.cpp).
The child owns a UDP-domain-43 publisher with the existing route type/QoS. Main bridge
callbacks serialize the original Image and enqueue without waiting for DDS publication.
The child publishes those serialized bytes using the existing
[rclpy Publisher API](https://github.com/ros2/rclpy/blob/humble/rclpy/rclpy/publisher.py).
CameraInfo, clock, IMU and other routes retain the original execution path.

The diagnostic permits one in-flight image and one pending image; new arrivals on a
full queue are counted and dropped. Pending/unconfirmed items at shutdown are reported
separately. This changes application-level image delivery and the publisher participant,
so startup observation cannot be treated as a perception/driving baseline. Source stamps,
route config and DDS QoS are unchanged. Main image serialization, source TCP queueing and
shared hardware contention can still stall.

Review `report.json` mode `autoware-camera-isolation`, `bridge.json.camera_isolation`,
`camera-worker.json`, `timestamp-analysis.json`, `startup.json` and `Player.log`. Metrics
include queue-full drops, unconfirmed enqueues, child publish/queue-wait times, active
work, matched image readers, main-loop gaps and image serialization time. The parent
closes the child before teardown; forced cleanup fails the diagnostic. The Linux child
also arms [a parent-death signal](https://man7.org/linux/man-pages/man2/PR_SET_PDEATHSIG.2const.html),
including a parent-ID race check. Tests use ROS-free child stand-ins; actual ROS child
startup, serialized publication and lifetime behavior require the terminal run.

## P1-04 platform logs for a failed run (prepared; unvalidated)

```powershell
.\.venv\Scripts\python.exe -m ruff check .
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe -m unittest discover -s scripts -p test_platform_diagnostics.py
}
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe setup.py --only platform-diagnostics `
        --diagnostic-run artifacts/phase1/autoware-bridge-20261101T131546905053Z
}
```

The selected existing run must be under `artifacts/phase1`. Its directory timestamp and
finished UTC report timestamp define the query window with one-minute margins. Naive,
reversed and over-two-hour run intervals are rejected. This stage is explicitly selected
and skipped by ordinary full/resume setup runs. No simulator, Docker container or
Autoware launch occurs; WSL may start to read logs but is not restarted/shut down.

`host/collect-windows-platform-events.ps1` queries retained System/Application events
using [Get-WinEvent time filters](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-winevent?view=powershell-5.1),
exports warnings/errors and GPU/resource/application-crash provider events, and marks
5000-record caps or unavailable logs as partial. It neither enables logging nor requests
elevation. `scripts/collect_platform_diagnostics.py` also exports journal boot ranges,
a UTC-window kernel log and keyword/context excerpt using
[journalctl field/time matches](https://www.freedesktop.org/software/systemd/man/latest/journalctl.html).
It uses `_TRANSPORT=kernel` without the implicit current-boot restriction of `-k`.

Review `windows-events.json`, `wsl-kernel-window.log`, `wsl-kernel-excerpt.log`,
`wsl-journal-boots.log` and `report.json` in the new
`artifacts/phase1/platform-diagnostics-<UTC>/` folder. Empty or unavailable history does
not exclude a stall/reset/OOM; retained coverage must be checked against the requested
window. Log results are evidence for review, not an automatic cause diagnosis.

## P1-04 raw-camera comparison (implemented; validation pending)

```powershell
.\.venv\Scripts\python.exe -m ruff check .
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe -m unittest discover -s scripts -p test_camera_publish_worker.py
}
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe setup.py --only autoware-camera-raw --startup-seconds 180
}
```

This opt-in loaded diagnostic uses the same process/queue policy as camera isolation,
but Image subscriptions request raw serialized data via
[Humble Node.create_subscription](https://github.com/ros2/rclpy/blob/humble/rclpy/rclpy/node.py).
The callback requires `bytes` and enqueues that payload unchanged; it never decodes it
to a Python Image or calls the image serializer. The existing child publishes the
serialized bytes with the same route type/QoS. CameraInfo and non-image routes retain
the previous path. Native buffer copying, IPC/pickle work and hardware pressure remain;
this is not zero-copy and does not repair the observed kernel allocation problem.

`report.json` mode is `autoware-camera-raw`; `bridge.json.camera_input_mode` is
`raw_serialized_bytes`. Inspect received counts/bytes,
`max_camera_enqueue_callback_seconds`, main-loop gaps, queue-full drops, unconfirmed
items, worker publish/wait times, cleanup and matched image readers alongside clock/IMU
traces and resource samples. Explicit serialization duration is `null` because the raw
path does not perform it. A small relative IMU age is insufficient if clock/data silence
is large. An experimental pass does not qualify source image consumption or driving.

The previous `autoware-camera-isolation` stage remains available as the typed-input
comparison, and ordinary `autoware-startup` retains synchronous baseline publication.
No source stamps, route configuration, DDS QoS, resource limits or firewall settings
are changed by this diagnostic. The six ROS-free worker tests do not replace the
Linux ROS runtime check.

## P1-04 worker lifecycle and nonblocking measurement (prepared)

Run the next narrow check in VS Code PowerShell; it needs no loaded simulation:

```powershell
.\.venv\Scripts\python.exe -m ruff check .
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe -m unittest discover -s scripts -p test_background_sampler.py
}
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe -m unittest discover -s scripts -p test_camera_publish_worker.py
}
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe setup.py --only camera-worker-lifecycle
}
```

This explicitly selected stage starts the existing development container if needed,
checks for a detected active Autoware/bridge session, then creates an idle image publisher
and separate publishers of one 2x2 and one 1920x1080 RGB frame on a diagnostic-only topic. No simulator,
Autoware or inference is started. The test uses the same worker and two-second shutdown
grace as the loaded case; no threshold relaxation or forced-exit success is permitted.
It does not verify camera consumption or a driving configuration.

Review `lifecycle.json`, outer `report.json`, and per-case `camera-worker.json` and
`camera-worker.teardown.log` under `artifacts/phase1/camera-worker-lifecycle-<UTC>/`.
The child records each ROS teardown call, worker return, Python exit handler entry,
watchdog cancellation and log close. It writes `stopped` after log close and captures
Python stacks every 250 ms through the exit handler. Parent metrics include exit code,
close duration, `phase_at_deadline`, `grace_exceeded` and `phase_at_force`. Five extra
seconds observe a late exit; exceeding the original two-second deadline remains a
failure even without forced termination. Loaded camera diagnostics also
export the stack log. Partial export is attempted after a failed lifecycle command.

The observer now samples resources in a single background job instead of waiting for
GPU queries in the sensor spin loop. Each resource result records request, collection
start/end and duration using the Linux monotonic clock; unfinished collection is
explicit. Requests do not queue behind a pending job, and sampler shutdown is bounded.
This does not remove graph/logging overhead or change sensor pass criteria. The three
ROS-free sampler tests and original eight worker tests passed earlier. The expanded
ten worker tests and three-case ROS lifecycle check passed in VS Code PowerShell:
`camera-worker-lifecycle-20261101T182512565289Z`, exit 0 and no shutdown overruns in
all cases. The two image cases had zero matched readers; loaded cleanup and delivery
remain unqualified. Next run the bounded raw-camera diagnostic with this tracing.

## Experimental row_step component overlay

The pinned ring-outlier filter omits output row_step. The minimal source patch is
`patches/universe/autoware_universe/0001-ring-outlier-row-step.patch`; dry-run application
passed against inspected source blob `bcea63c4b353b2d064eccc6dfb54820be8636a20`.
`build_pointcloud_overlay.sh` creates an isolated source/build workspace.
`finish_pointcloud_component.py` uses the CMake target compiling the patched source,
then copies the installed package with symlinks dereferenced and replaces only its
shared library. Original installed sources/binaries are retained. Build logs are under
`artifacts/phase1/pointcloud-build-20261101T200035Z/`. The shared library built successfully;
runtime metadata verification passed in `autoware-bridge-20261101T202400535935Z`:
896 nonempty valid filtered clouds, zero invalid layouts and zero row_step warnings,
with the expected library observed in process maps. The overall diagnostic failed
late camera-worker exit (2.494 s); timing and localization remain unresolved.

Once `component-build.json` reports `component_built`, explicit validation is:

```powershell
.\.venv\Scripts\python.exe setup.py --only autoware-camera-raw --startup-seconds 180 --pointcloud-overlay /tmp/driveguard-pointcloud-build-20261101T200035Z/component-install
```

This option is accepted only for the explicitly selected raw-camera diagnostic.
Preflight verifies the built shared-library hash against the component manifest.
The supervisor checks `/proc` maps for the actual loaded overlay library and samples
`/sensing/lidar/top/pointcloud_before_sync` metadata. Qualification requires three
nonempty, consistent-layout samples and zero invalid layouts. No data is repaired in
the observer. This adds a passive subscriber and is an experimental topology change.
Source-only or build-only success is not runtime verification; timing, localization,
shutdown acceptance and all remaining P1-04 contracts still apply independently.

## Owned-process memory profiling

Bounded Autoware observations now attach `process_memory` to each existing background
resource sample. The collector reads only recorded session PIDs, checks start ticks
before/after reading, and retains resident/swap/anonymous/file/shared memory with
command labels. Missing data stays unavailable. It performs no Windows event or kernel
log query. Audit version 3 reports per-process peaks without summing shared RSS.

Run `autoware-bridge-20261101T212918021798Z` validated collection with 18 snapshots
and 67 process identities. Root pointcloud and traffic-light containers plus pose
initializer were the largest sampled resident consumers. Effective map parameters
and per-component ownership inside containers remain to be checked before changing
their behavior. The overall diagnostic still failed late natural worker exit.
