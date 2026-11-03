# Phase 1 runtime interface record

## Current P1-04 contract review

**P1-04 DONE.** See the [acceptance record](p1-04-acceptance.md) and machine-readable
`p104-review.json`. The latest reviewed run is
`autoware-bridge-20261101T233907283677Z`: 175 total / 171 new nodes, 1223 valid
nonempty filtered clouds, natural camera-worker exit 1.8911 s, zero force/overrun,
61 endpoint contracts, 27 API schemas and 12 live `use_sim_time=true` responses.
Dedicated timing, known gaps and the baseline/scoring handoff are explicit in that
record. The preceding integrated run below is retained as corroborating evidence.

This section supersedes the older discovery-only worksheets below. Integrated run
`autoware-bridge-20261101T230720242247Z` passed the 180-second startup/cleanup check:
175 nodes observed, 1173 valid nonempty filtered clouds, zero invalid layouts,
camera-worker natural exit 1.1932 seconds (limit 2 seconds), exit 0, no force and
no remaining owned Autoware processes. Runtime snapshot captured 61 topics with
endpoint QoS and 27 API services. This records an experimental local platform,
not a healthy driving baseline: raw serialized image queue capacity is one with
drop-newest, and both isolated cloud and TensorRT overlays are explicit conditions.

P1-04 acceptance concerns interface characterization. Independent simulator truth
is P1-05; successful localization, routing, engagement and driving are P1-06.
Neither discovery nor this stage's exit code proves those later gates.

### Frames, payloads, units and timing

Exact endpoint names/types and QoS are retained in `startup.json.runtime_interfaces`;
first numeric payloads and per-stream receive counts/gaps are in
`p104-interfaces.json`. Source-backed units describe the interface convention;
independent physical calibration and position/speed truth remain P1-05 work.

| Interface | Payload/frame contract | Nominal units / limits |
| --- | --- | --- |
| `/clock` | `Clock.clock`, simulation epoch; no frame | seconds + nanoseconds; message arrival alone does not prove advancement |
| Raw IMU `/sensing/imu/tamagawa/imu_raw` | `Imu`, `tamagawa/imu_link`; static path through `sensor_kit_base_link` to `base_link` observed | acceleration m/s², angular velocity rad/s; orientation is not independently qualified |
| Corrected IMU `/sensing/imu/imu_data` | `Imu`, `base_link`; actual gyro-odometer input | same SI units; timestamps remain simulation time |
| `/sensing/vehicle_velocity_converter/twist_with_covariance` | `TwistWithCovarianceStamped`, `base_link` | linear m/s, angular rad/s; asynchronous clock comparison can produce a small negative signed age |
| `/vehicle/status/velocity_status` | `VelocityReport`, `base_link` | longitudinal/lateral m/s, heading rate rad/s; source uses local vehicle velocity and Unity-to-ROS axis conversion |
| `/vehicle/status/steering_status` | `SteeringReport`, standalone `stamp` (no Header/frame field) | tire angle radians; source applies negative sign and `Deg2Rad` |
| GNSS `/sensing/gnss/pose` and `/sensing/gnss/pose_with_covariance` | PoseStamped / PoseWithCovarianceStamped, `map`, MGRS position | metres, covariance nominally m²; publisher assigns position, not a valid orientation; not independent ego truth |
| Camera info `/sensing/camera/traffic_light/camera_info` | CameraInfo, `traffic_light_left_camera/camera_optical_link` | 1920×1080; intrinsics in pixels; plumb_bob with five zero distortion coefficients in captured sample |
| Camera `/sensing/camera/traffic_light/image_raw` | Image, same optical frame; experimental separate-process publisher | bgr8, 1920×1080, step 5760, 6220800 bytes; queue drops are retained, not treated as successful delivery |
| LiDAR raw / raw_ex | PointCloud2, `velodyne_top`; ring output `base_link` | XYZ/distance metres; raw stride 24 bytes, raw_ex stride 32; exact names/types/offsets in the direct metadata capture; output row_step verified against width × point_step |

Units/frame source: AWSIM `ImuRos2Publisher.cs`, `AccelVehicleReportRos2Publisher.cs`,
`GnssRos2Publisher.cs`, `CameraRos2Publisher.cs`, and installed ROS message definitions.
Relevant AWSIM source is under `artifacts/AWSIM/Assets/Awsim/Scripts/Entity/`.

Direct payload metadata is retained in
`windows-wsl-dds-20261101T235229790385Z/topics.json`: raw_ex uses float32 XYZ,
azimuth/elevation/distance, uint8 intensity/return_type, uint16 channel and uint32
time_stamp. Vendor angles are radians and the uint32 time value is a nanosecond
offset from the sensor trigger, not an absolute simulation epoch. Intensity is
simulated return strength, not a calibrated physical measurement.
[RGL 0.18.0 field definitions](https://raw.githubusercontent.com/RobotecAI/RobotecGPULidar/v0.18.0/include/rgl/api/core.h)
define these conventions; AWSIM's PointCloudFormatLibrary maps the fields. Do not
interpret vendor ray angles as an independently calibrated vehicle orientation.

Clock contract: the selected scene serializes `_timeSourceType: 0` (Unity), and
`TimeSourceFactory` selects `UnityTimeSource`, which reads `Time.timeAsDouble` on
its main thread and returns its last reading on other threads. Clock publishing
uses a separate wall-sleeping thread. Repeated/frozen stamps are therefore distinct
from absent messages; repeated zero stamps were observed at startup before
advancement. Fresh player sessions restart at zero in the saved receiver reports.
No pause/resume/reset service is exposed in the captured simulator graph. Such
operations are **unsupported by the current automation contract**, not verified
live controls; stop/restart uses a fresh session and must invalidate previous timing
state. User-triggered Unity pause/resume has not been tested. No scoring run may
continue across a backward stamp or stalled simulation clock.

Timing qualification remains bounded: receive intervals are Linux monotonic time;
header/clock differences are signed simulation-time differences, not calibrated
Windows-to-ROS latency. Startup transients and receive gaps are retained. The
scenario's 0.5-second observation-gap bound is unchanged; interface capture does
not waive it or authorize scoring on a degraded stream.

### AD API command contracts

Installed nested schemas and response constants are captured by the dedicated
receiver. `status.success` determines success; numeric code zero alone is insufficient.
Generic AD API errors: UNKNOWN 50000, SERVICE_UNREADY 50001, SERVICE_TIMEOUT 50002,
TRANSFORM_ERROR 50003, PARAMETER_ERROR 50004; warnings DEPRECATED 60000 and NO_EFFECT
60001. Do not confuse these with legacy external-API SUCCESS/IGNORED/WARN/ERROR
codes 1/2/3/4. No operator AD API command was issued by these diagnostics.

| Operation | Request / preconditions / result semantics |
| --- | --- |
| `/api/localization/initialize` | `pose` sequence length ≤1 of PoseWithCovarianceStamped; explicit pose needs correct frame, SI position, valid quaternion/covariance. Empty sequence requests automatic initialization. Adapter requires internal initialization service; internal estimator must be ready and initialization safe. Errors: UNSAFE=1, GNSS_SUPPORT=2, GNSS=3, ESTIMATION=4. Observed automatic failure status 4 is an estimation failure, not success. Verify initialization state INITIALIZED=3 before baseline routing. |
| `/api/routing/set_route_points` | Header + RouteOption.allow_goal_modification + goal Pose + waypoint Poses. Use `map`, metres, unit quaternion; adapter requires route state UNSET and internal planner ready. Errors: INVALID_STATE/ROUTE_EXISTS=1, PLANNER_UNREADY=2, PLANNER_FAILED=3, REROUTE_FAILED=4. Replacing a set route uses change-route API, not an unconditional repeat of set-route. |
| `/api/routing/set_route` | Header, option and route segments, exact nested schema captured. Same UNSET/planner gate; segment IDs must belong to loaded lanelet map. |
| `/api/routing/clear_route` | Empty request. During autonomous control, adapter checks configured stopped-duration condition before clearing; missing internal service is failure. Clearing a route is not an emergency-stop substitute. |
| `/api/operation_mode/change_to_autonomous` | Empty request. Mode availability is gated by diagnostics/transition manager; inspect `/api/operation_mode/state` flags and initialization/route/control readiness. ERROR_NOT_AVAILABLE=1, ERROR_IN_TRANSITION=2. A response is not independent evidence of vehicle motion or route success. |
| `/api/operation_mode/change_to_stop` | Empty request, same availability/status forwarding. Operator abort candidate: request stop, inspect status, then independently verify fresh velocity below scenario threshold for required duration. Stopped verification is deferred to P1-05/P1-06. |
| `/api/operation_mode/enable_autoware_control` and `disable_autoware_control` | Empty requests. Enable checks current-mode availability; disable forwards control=false. Releasing control alone does not prove the vehicle stopped. |
| Legacy `/api/autoware/set/engage` | `tier4_external_api_msgs/srv/Engage`, boolean engage; retained for compatibility discovery. Prefer modern operation-mode services; no legacy execution outcome is qualified. |

Source review: core `autoware_default_adapi/src/localization.cpp`, `routing.cpp`,
and Universe `autoware_default_adapi_universe/src/operation_mode.cpp`; excerpts are
retained in `artifacts/phase1/p104-contract-sources.txt`. Some adapter branches log
an unavailable internal service and return the default unsuccessful status; callers
must not infer success from a default code.

Fault wiring boundary: raw IMU is a source-backed candidate for a sustained delay
experiment because corrected IMU, distortion correction and gyro odometry consume
this path. GNSS position is used for initialization in this configuration; an ongoing
GNSS-fusion effect is not assumed. There is no accepted fault relay yet. Pass-through
latency, exact remapping and zero-bypass verification belong to the fault-wiring gate
after baseline qualification; current endpoint captures are its input, not its proof.

## Historical discovery notes (superseded by the completion record above)

Status: Windows AWSIM -> WSL container DDS reception verified 2026-10-31 over Cyclone DDS
TCP and WSL localhost forwarding, domain 42, without firewall changes. A bounded capture
received clock and LiDAR samples and discovered 26 topics / 13 services. This supersedes
the failed 2026-10-27 Linux graphics capture. Full Autoware interfaces and baseline remain open.
Evidence: [topic/QoS/sample report](../artifacts/phase1/windows-wsl-dds-20261031T212537381265Z/topics.json),
[platform report](../artifacts/phase1/windows-wsl-dds-20261031T212537381265Z/report.json).
Graph discovery alone does not establish delivery for topics not sampled below.

## Confirmed bounded observations (2026-10-31)

Subsequent user-run sustained capture `windows-wsl-dds-20261101T030557303854Z` also passed:
10601 clock and 1113 LiDAR messages, receiver rates about 96.73 / 10.32 Hz, maximum receive
gaps 0.0602 / 0.1621 seconds. JSON reviewed on November 1 without running terminal commands.
These receive-span measurements do not establish end-to-end latency or drop rate.
The TCP-to-UDP adapter has since passed bounded checks, including loaded run
`autoware-bridge-20261101T182744285955Z`. Its 169-node startup and natural cleanup
do not qualify sensor health: raw IMU observer callbacks had a 7.53-second gap while
source reception continued. See [P1-05 ground-truth contract](ground-truth-contract.md)
for source-backed candidates, missing signals and qualification tasks.

| Interface | Type / publisher | Observed data and publisher QoS |
| --- | --- | --- |
| `/clock` | `rosgraph_msgs/msg/Clock`, `/AWSIM` | 161 messages; simulation time advanced 0 -> 289999794 ns. Reliable, volatile, depth 1 |
| `/sensing/lidar/top/pointcloud_raw` | `sensor_msgs/msg/PointCloud2`, `/RobotecGPULidar` | 3 nonempty samples; last frame `velodyne_top`, width 27075, height 1, point step 24, 649800 data bytes. Best effort, volatile, depth 5 |

GNSS pose/covariance, IMU, camera, vehicle feedback and control command topic names/types
were discovered; payload delivery for those streams is not yet verified. The receiver used
best-effort, volatile sensor QoS. This short startup capture does not establish steady rates,
latency, drop rates, pause/reset behavior, independent ground truth or route execution.
TCP is a platform condition to retain in experiment provenance. The existing multi-process
Autoware launch uses UDP/loopback and must be integrated deliberately; pointing every
process at the receiver's fixed TCP listen port would cause bind conflicts.

## Static facts from this repository

| Item | Repository evidence | Live verification needed |
| --- | --- | --- |
| ROS | `/opt/ros/humble/setup.bash` sourced by launch scripts | Installed distro and package versions |
| DDS | `rmw_cyclonedds_cpp`, `$HOME/cyclonedds.xml` | Effective RMW, domain, discovery and QoS compatibility |
| Simulator | AWSIM v2.0.1 Lightweight archive, checksum in `pins.env` | Loaded scene, rendering, clock and publishing |
| Map | Shinjuku v2.0.0 archive, `Shinjuku-Map/map` | Actual map hash, frame and valid lane poses |
| Autoware | `e2e_simulator.launch.xml`, `sample_vehicle`, `awsim_sensor_kit`, vehicle interface enabled | Expanded launch/remaps and loaded configuration |
| LiDAR candidate | `/sensing/lidar/top/pointcloud_raw` checked by `autoware_LTerm2` | Publisher, subscribers, actual samples, type, QoS, relay routing |
| GNSS candidate | `/sensing/gnss/pose` used by offline unit-test fixtures | Existence is unverified; fixtures do not establish a runtime interface |
| Configurations | `comfortable_stop_enabled` / `comfortable_stop_disabled` selected | MRM `use_comfortable_stop` true/false; effective runtime application pending |

## Live interface worksheet

Complete from the pinned running system. For each row record exact name, message/service
type, publisher and subscriber nodes, QoS, header/time domain, frame, units, update rate,
evidence artifact, and verification date. Use `unavailable` explicitly when appropriate.

| Role | Exact interface / type | Status | Required verification |
| --- | --- | --- | --- |
| Simulator clock | `/clock`, `rosgraph_msgs/msg/Clock` | Delivery/advancement verified in bounded TCP capture | Pause/reset behavior and `use_sim_time` on Autoware nodes remain open |
| Simulator vehicle pose | `/sensing/gnss/pose`, `geometry_msgs/msg/PoseStamped` candidate | Source-backed position only; not qualified truth | GNSS publisher does not assign orientation; verify offset/frame/map alignment and independence from faulted GNSS |
| Simulator vehicle speed | `/vehicle/status/velocity_status`, `autoware_vehicle_msgs/msg/VelocityReport` candidate | Simulator source and bridge counts observed; numeric qualification pending | Verify m/s, body frame, timestamps and planar speed against displacement |
| Collision | TBD | Unverified | Simulator source, no-collision semantics, demonstrated event; silence is not false |
| Route completion | TBD | Unverified | Independent goal/route observation or documented monitor-derived geometric criterion; do not treat stack status alone as primary ground truth |
| LiDAR input/output | `/sensing/lidar/top/pointcloud_raw`, `sensor_msgs/msg/PointCloud2` | Simulator-to-container delivery verified in bounded TCP capture | Autoware subscribers, sustained delivery and relay/zero-bypass paths remain open |
| GNSS input/output | TBD | Unverified | Actual sensor input used by this configuration and zero bypass |
| Delay target | TBD | Unverified | Select supported stream; message ordering and latency budget |
| Localization initialization | TBD | Unverified | Supported AD API service, request schema, readiness/result semantics |
| Route setup/reset | TBD | Unverified | Supported AD API services, coordinate/frame requirements |
| Operation mode / engage | TBD | Unverified | Preconditions, supported AD API, response/error semantics |
| Operator abort | TBD | Unverified | Supported stop request and independent stopped observation |
| Diagnostics / MRM | TBD | Unverified | Supplemental only; never replace simulator ground truth |

## P1-04 AD API discovery and remaining acceptance

### Captured LiDAR metadata fault path

The latest endpoint snapshot identifies this path (all PointCloud2):
`/sensing/lidar/top/ring_outlier_filter` publishes
`/sensing/lidar/top/pointcloud_before_sync` (best effort, volatile, keep-last 5).
`/sensing/lidar/concatenated/pointcloud_relay_ring_to_concat` subscribes with depth 10
and republishes `/sensing/lidar/concatenated/pointcloud` (best effort, volatile,
keep-last 10). Downstream consumers include localization crop-box (depth 5),
perception crop-box (depth 5) and occupancy-grid map (depth 1).

Container source inspection found that ring-outlier `set_up_pointcloud_format` sets
height=1, width, fields, endianness and density but omits row_step. Inspected Git blob
`bcea63c4b353b2d064eccc6dfb54820be8636a20`. Prepared patch sets row_step to
width * point_step; `git apply --check` passed. No sensor payload, frame or timestamp
is rewritten by this patch. Build and runtime verification are separate gates.

Runtime verification passed in `autoware-bridge-20261101T202400535935Z`: actual
loaded library matched the isolated prefix, 896 nonempty filtered clouds had valid
layout, and row_step mismatch warnings were absent. Last sample: base_link, width
26741, height 1, point_step 16, row_step 427856, data bytes 427856. Overall run still
failed the two-second worker-exit gate; this is not timing/localization qualification.

### Captured API field schemas

From the installed generated types in `startup.json.runtime_interfaces`:

| Service type | Request fields | Response fields |
| --- | --- | --- |
| InitializeLocalization | `pose`: sequence of PoseWithCovarianceStamped, maximum length 1 | `status`: ResponseStatus |
| SetRoutePoints | `header`: Header; `option`: RouteOption; `goal`: Pose; `waypoints`: sequence of Pose | `status`: ResponseStatus |
| ChangeOperationMode | Empty request | `status`: ResponseStatus |

These are captured top-level schemas. Nested status constants, preconditions and
actual command outcomes remain to be verified; empty requests do not waive readiness.

Executed interface capture: `autoware-bridge-20261101T193246031247Z/startup.json`,
key `runtime_interfaces`, status `captured`: **59 topics**, **27 API service schemas**,
zero reported capture errors. Includes actual publisher/subscriber QoS and top-level
installed request/response fields. Observation preceded the 6.193 s interface capture;
the capture did not invoke services. Automatic pose initialization by the launched
stack separately failed with status 4 ('align server failed'). This run failed overall
on late natural camera-worker exit (2.752 s); sensor health remains unqualified.

Saved loaded run `autoware-bridge-20261101T182744285955Z/startup.json` discovered
the following services. This is name/type evidence, not proof of readiness, successful
calls, command acknowledgement or stopped vehicle behavior. No service was called.

| Operation | Exact service | Discovered type |
| --- | --- | --- |
| Localization initialization | `/api/localization/initialize` | `autoware_adapi_v1_msgs/srv/InitializeLocalization` |
| Route using poses | `/api/routing/set_route_points` | `autoware_adapi_v1_msgs/srv/SetRoutePoints` |
| Route using map segments | `/api/routing/set_route` | `autoware_adapi_v1_msgs/srv/SetRoute` |
| Clear route | `/api/routing/clear_route` | `autoware_adapi_v1_msgs/srv/ClearRoute` |
| Autonomous operation request | `/api/operation_mode/change_to_autonomous` | `autoware_adapi_v1_msgs/srv/ChangeOperationMode` |
| Stop-mode request candidate | `/api/operation_mode/change_to_stop` | `autoware_adapi_v1_msgs/srv/ChangeOperationMode` |
| Enable/disable control | `/api/operation_mode/enable_autoware_control`, `/api/operation_mode/disable_autoware_control` | `autoware_adapi_v1_msgs/srv/ChangeOperationMode` |
| Legacy engage interface | `/api/autoware/set/engage` | `tier4_external_api_msgs/srv/Engage` |

Prepared supervisor capture writes `startup.json.runtime_interfaces` after the timed
observation, before owned stack cleanup. It records publisher/subscriber identities,
type, QoS (including duration fields), and installed AD API top-level request/response
schemas. Capture errors are explicit. Service schemas do not establish preconditions,
response status-code meanings or actual success; those need installed-source review.

P1-04 cannot close until the record distinguishes verified facts from unavailable
evidence for every required contract: effective endpoint QoS; header frames and units;
clock advancement/reset/pause and effective `use_sim_time`; supported API schemas,
preconditions and response/error semantics; and an explained or resolved observer gap.
Manual routing/engage execution belongs to the later baseline gate. Independent
simulator scoring truth belongs to P1-05, which remains deferred until P1-04 is DONE.

## Configuration comparison decision

Both configurations must identify source pins, launch arguments, parameter files and hashes.
Record the single intended experimental difference and hypothesis; hold scenario, map,
models, seed, criteria and fault schedule fixed. Do not call the same launch setup two
configurations. The user delegated selection: `comfortable_stop_enabled` and
`comfortable_stop_disabled` differ only in MRM handler `use_comfortable_stop`.
See [profiles and pinned-source rationale](../config/autoware/README.md).
Effective parameter hashes/dumps remain pending live execution; existing launch scripts
do not yet load these profiles.

## Sensor path gate

Record original publisher -> relay input -> relay output -> every intended Autoware
subscriber. Inspect expanded launch files and live endpoint information. Verify there is
no remaining direct subscription to the original sensor topic. First demonstrate unchanged
pass-through behavior and measure latency; fault suppression alone does not prove correct
wiring. No live fault implementation is accepted before this worksheet and baseline gate.

### P1-07 frozen relay inventory (2026-11-03)

The intended relay topic/remap inventory is frozen in
[config/dds/relay-inventory.json](../config/dds/relay-inventory.json), derived from the
qualified P1-06 endpoint capture
(`autoware-bridge-20261103T155142313217Z/startup.json`, `runtime_interfaces`, 57 topics).
Five targets are declared: both raw LiDAR clouds, both GNSS poses and raw IMU.
`/driveguard/ground_truth` and `/clock` are explicitly excluded and must never cross the
fault relay. `/sensing/gnss_poser` is recorded as an allowed coexisting publisher of
`/sensing/gnss/pose_with_covariance`; it was silent in the captured profile because no
`/sensing/gnss/ublox/nav_sat_fix` publisher existed.

Wiring: the bridge now supports an optional per-route `local_topic`
([windows-bridge-routes-relay.json](../config/dds/windows-bridge-routes-relay.json) moves
the five target publications to `/driveguard/relay/...` names), and
`scripts/sensor_relay.py` republishes each relay input byte-identically on the original
topic name with the inventory QoS. `scripts/check_relay_no_bypass.py` verifies a captured
endpoint graph in two modes: `direct` asserts the pre-relay baseline and `relayed` proves
relay-only publication, bridge-only relay inputs, no unexpected taps and intact required
subscribers. The retained P1-06 capture passes `direct` and fails `relayed` with five
explicit bypass findings
([p107-direct-baseline-20261103.json](../artifacts/phase1/p107-direct-baseline-20261103.json)).
Graph verification alone is not delivery proof: the live gate additionally requires nonzero
relay forward counts and a measured pass-through latency.

**Live proof passed (2026-11-03):** run `autoware-bridge-20261103T185014830363Z`
(`setup.py --only relay-passthrough --empty-road-perception`) forwarded every target
through the relay — 2,035/2,036 LiDAR clouds, 204 GNSS poses each and 6,116 IMU samples —
with a clean bounded-worker drain, and its 64-topic endpoint capture passed the `relayed`
no-bypass check with zero failures (`p107-no-bypass.json`). Worst-case enqueue-to-publish
relay time was 0.108 s for PointCloud2 under load, 0.035 s for GNSS and 0.088 s for IMU.
A pass-through latency budget still requires explicit agreement (tracker D-05); this proof
defines no fault behavior and is scoped to the camera-excluded/empty-road profile.
