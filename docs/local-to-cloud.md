# Local development first, cloud qualification later

Decision date: 2026-10-26. User explicitly selected the current laptop for development
and cloud migration later. The earlier 8 GB reference-profile assessment is a capacity
observation, not a reason to stop implementation.

[Autoware installation guidance](https://docs.autoware.org/main/installation/) describes
hardware figures as general recommendations and supports scaling/customization. The
combined AWSIM, perception models and graphical workload must still be measured here.

## Current qualification (2026-11-01)

**P1-04 DONE:** the local integrated interface capture passed with 175 total / 171
new nodes, 1223 valid filtered clouds, 61 topic contracts, 27 API schemas, 12 live
simulation-time responses and camera-worker natural exit in 1.8911 seconds.
See [acceptance and limitations](p1-04-acceptance.md). **P1-05 DONE** for the independent
producer contract and bounded qualification; see [truth acceptance](p1-05-acceptance.md).
localization/driving and timing readiness remain P1-06 work. The unchanged 0.5-second
observation-gap bound is not met by every stream; no fault score is qualified.
P1-02's bounded build/launch/identity acceptance is also satisfied. This does not
certify reference hardware capacity or complete Phase 1.

### Historical diagnostic progress (superseded by the acceptance record)

An isolated opt-in TensorRT patch now avoids builder creation for the tested cached
FP16 classifier engines. Four standalone startups passed: measured peak RSS fell
from 4.78–4.86 GiB to about 0.46 GiB, startup from 48–50 s to 2–3 s, with unchanged
engine hashes. This is a single ordered comparison, not full-stack qualification.
Image inference and invalid-cache/profile fallback tests precede any simulator
activation. See [model preparation](model-preparation.md) for the patch and evidence.

Source/cache inspection found traffic-light engine preparation unfinished in the
loaded observation: no classifier engine cache existed, while CenterPoint caches
were present. A standalone sequential build-only helper now separates model
preparation from simulation. Both engines now build and load from cache; verification
passed exit 0 with two clean process exits and no recompilation. Cached startup still
initializes the large builder library, so memory reduction is not yet demonstrated.
See [model preparation](model-preparation.md) for evidence and next source inspection.
Cache loading alone does not prove inference or resolve P1-04.

Newest process-profile run `autoware-bridge-20261101T212918021798Z` identifies the
largest sampled resident footprints: root pointcloud container 2.43 GiB, traffic-light
container 2.42 GiB, pose initializer 1.46 GiB. These are separate-time RSS peaks that
include shared pages, not additive unique RAM. Global available memory fell to
153.27 MiB and swap use reached 4.77 GiB. The overall run failed 2.3837 s natural
worker exit; the cloud metadata fix remained verified (961 valid nonempty clouds).
Next inspect these processes' map/cloud retention and effective inputs before a
controlled resource mitigation. No additional platform logs or system-setting
changes were made. P1-04 remains ACTIVE; P1-05 remains deferred.

Saved-resource analysis identifies a local memory-pressure lead: available WSL memory
fell to 282.36 MiB while swap use rose from zero to 4.24 GiB during the latest loaded
observation. Collection ended 39.966 s before worker shutdown, so the shutdown cause
is not established. Offline audit version 2 records that coverage gap and passed five
tests. Platform-log collection was not approved; no new platform logs or system-setting
changes were made. Next verify effective map-loading configuration and memory ownership
before choosing a resource mitigation. No unchanged loaded retry is justified yet.

Latest exit-instrumented run `autoware-bridge-20261101T204757226939Z` still failed
the two-second gate (natural exit 2.7737 s). The child remained present after trace
cleanup, with sampled uninterruptible waits and `__folio_lock_or_retry` wait channels;
the exact backing mapping/resource cause remains unknown. The monitor sampled within
70.4 ms gaps, so delayed parent observation alone does not explain the trace.
The metadata fix stayed verified (921 nonempty valid clouds). A separate Windows
progress JSON file-lock crash was fixed and covered by two passing regression tests.
P1-04 remains ACTIVE; P1-05 is deferred.

Source-backed row_step fix is now built and runtime verified using an explicit
isolated component overlay. Run `autoware-bridge-20261101T202400535935Z` observed
the patched library, 896 valid nonempty filtered clouds and no row_step warnings.
It still failed overall: natural camera-worker exit took 2.494 s, raw IMU gap peaked
at 4.874 s, and automatic localization alignment failed. The original installation
remains unchanged; do not treat the experimental overlay as a qualified baseline.
P1-04 stays ACTIVE; P1-05 stays deferred.

Newest instrumented run `autoware-bridge-20261101T193246031247Z` failed overall:
camera worker exited naturally in 2.752 s, exceeding the two-second gate. Ruff and
two audit tests passed. Interface discovery captured 59 topics and 27 service schemas.
A 6.522 s raw IMU gap overlaps a 3.825 s observer spin call and a slow background
GPU probe; causation remains unresolved. Stack logs also show automatic localization
alignment failure and a processed PointCloud2 row_step mismatch. Investigate saved
evidence before another loaded run. P1-04 stays ACTIVE and P1-05 remains deferred.

P1-04 must finish first. P1-05 is deferred; its source/contract draft is reference only.
See [ground-truth contract](ground-truth-contract.md) for detailed tasks. The 7.53 s
observer IMU gap contains 262 source IMU and 410 source clock callbacks; it does not
establish a simulator publishing outage. An offline reproducible audit is prepared.
Simulator speed/position have source-backed candidates, but orientation, collision,
map alignment and independent goal completion still require qualification before scoring.

The pinned image and Windows AWSIM player are built. Runtime testing uses Windows
Direct3D AWSIM with Autoware in WSL; Linux AWSIM Vulkan remains unusable on this setup.
The 180-second transport-only test passed, but repeated loaded Autoware runs remain
unqualified because clock/sensor delivery stalls. P1-04 is active; localization,
independent ground truth (P1-05) and manual driving have not been qualified.

Latest loaded diagnostic `autoware-bridge-20261101T182744285955Z` passed its bounded
180-second startup/transport check with 169 new nodes. Camera-worker exit was natural,
code 0 in 1.8869 s, within the original two-second deadline. It published 1,020 images,
dropped 51 and left no unconfirmed enqueues. This is one successful cleanup, not proof
of a repeatable fix. Raw IMU callbacks still had a 7.5268 s gap (corrected IMU 3.0989 s),
so sensor health remains unqualified despite fresh final inputs. Next correlate those
gaps against source/observer traces and resource intervals before another loaded run.

Platform evidence `platform-diagnostics-20261101T165330207103Z` confirms a WSL
kernel page-allocation failure during `nvidia-smi` at 13:18:48 UTC, with almost all
8 GiB swap free. The TCP write error preceded it by about 14.5 seconds, so the warning
is not a proven initiating cause. Filtered Windows events provide no positive reset
evidence, and no OOM kill was found in that window. Keep the earlier confirmed OOM
from the original 2 GiB-swap run distinct from this later allocation warning.

The raw-camera diagnostic `autoware-camera-raw` has now been exercised: run
`autoware-bridge-20261101T170158847517Z` observed startup with 165 nodes and live final
inputs, but failed worker cleanup. It published 932 images and counted 70 queue drops;
maximum source IMU age was 1.38 seconds. This improves the measured loaded behavior
without qualifying sensor health or a driving baseline. CPU-only worker-lifecycle
diagnostics and background resource sampling passed focused host tests. The unloaded
ROS lifecycle run `camera-worker-lifecycle-20261101T173823418718Z` passed both cases
without forced cleanup (129/79 ms close). Next repeat the raw-camera diagnostic with
the new asynchronous observer and teardown logging. That loaded retry
(`autoware-bridge-20261101T174540935650Z`) observed 160 nodes and live final inputs;
background sampling closed cleanly, but worker exit still required termination. ROS
node/context teardown returned before the deadline; loaded cleanup remains unqualified.
Prepared tracing now distinguishes worker return, Python exit handlers, watchdog
cancellation and log close, retaining stack capture through the exit handlers.
Five extra seconds collect diagnostic evidence after the two-second acceptance deadline;
a natural late exit still fails. Expanded CPU lifecycle run
`camera-worker-lifecycle-20261101T182512565289Z` passed idle, tiny and 1920x1080 RGB
cases (111/91/139 ms close), with exit 0 and no deadline overruns or forced termination.
Ruff and ten worker tests also passed in the user's VS Code terminal. The image cases
had no matched readers; loaded cleanup remains unresolved. Next run the bounded
180-second raw-camera diagnostic with the validated tracing. The raw-camera mode
keeps the isolated publisher and counted drop-newest queue,
avoids typed Image conversion, and still incurs native/IPC copies. Preserve
message stamps, QoS and queue/drop evidence. Do not retry unchanged full-stack runs,
increase swap again, or treat a reduced/experimental configuration as the baseline.
Use the current commands in [project-tracker.md](project-tracker.md).

## Local sequence

1. Install Docker Engine and NVIDIA Container Toolkit in Ubuntu 22.04 WSL using
   `host/setup-wsl.sh`. Retain the Windows NVIDIA driver; do not install a Linux GPU driver.
2. Verify Docker daemon/Compose and GPU enumeration in a small container. Record image
   digest and toolkit/engine versions. This is not yet CUDA inference or Unity validation.
3. Build the pinned repository with `docker-compose.local.yml` (2 package workers,
   2 compiler jobs). If out-of-memory occurs, retry 1/1 and measure peak RAM/swap rather
   than changing source pins. Keep full build logs and report concrete failures.

   `bash host/build-local.sh` validates merged Compose settings, builds, and writes a
   timestamped log and numeric `.exit` status under `artifacts/phase1`. For a long WSL
   build, keep the `wsl.exe ... bash host/build-local.sh` process running; a systemd service
   alone does not keep the WSL distribution alive. A zero exit status requires a completed
   build log/image as supporting evidence. Keep WSL and the laptop awake.
4. Use the built Windows AWSIM player and existing localhost TCP-to-UDP bridge. Record
   rendering, clock/LiDAR liveness, timestamp age and resources before adding stack load.
5. Observe Autoware with RViz disabled and the verified-source simulator sensor overlay;
   preserve sensors/models outside explicitly labeled diagnostics. Resolve loaded liveness
   and sensor health before localization initialization or a manual route attempt.
6. Capture live interfaces, validate ground truth and apply the selected MRM profiles
   through a verified launch overlay. Continue offline contracts while builds run.

Do not increase WSL memory automatically or shut down active WSL sessions. Decide memory
and swap changes from actual failures and Windows headroom. Changes to scene rendering
quality must be recorded; algorithm/model/sensor changes create a separate configuration.

## Cloud sequence

Cloud work follows local development; no instances or paid resources are provisioned now.

1. Choose provider/account/region/budget and a GPU instance after local memory profiling.
   Reuse the same pins, patches, scenarios, MRM profiles and result schema.
2. Use a Linux filesystem for build data and persist models/TensorRT caches by GPU/software
   identity. Rebuild engines when GPU or TensorRT compatibility requires it.
3. Export/build the container with a recorded digest; retain source/configuration hashes.
   Configure graphical access needed by AWSIM and qualify it independently.
4. Re-run baseline and fault qualification on cloud. Record the platform difference;
   local and cloud timing results are separate experimental conditions.
5. Add GPU CI/artifact retention, then automate shutdown and cost limits before scheduled
   experiments. Only provision billable resources after the user authorizes the concrete plan.

Exit evidence remains a real route, verified sensor paths, independent ground truth and
saved results. Neither hardware recommendations nor container installation establish success.

## Terminal workflow

User preference recorded 2026-10-26: show commands and their output in a visible terminal;
explain each step before running it. Do not launch future builds in hidden windows.
The following is a historical build-log reference, not a claim that a build is currently
running. Current P1-04 work uses individual `setup.py --only` stages from the tracker:

```powershell
Get-Content .\artifacts\phase1\local-build-20261026T232433Z.log -Tail 40
```

The build stages are base Ubuntu packages -> pinned Autoware checkout -> ROS/CUDA/TensorRT
dependencies -> locked source imports and patches -> Autoware compilation -> AWSIM/map/models
-> launch configuration and file checks. Ansible `TASK` lines show dependency installation;
colcon package messages appear when compilation begins. Download/install tasks can be quiet
for several minutes; silence by itself does not establish a hung process.

For future builds, use an ordinary visible PowerShell/IDE terminal:

```powershell
wsl -d Ubuntu-22.04 -u root
```

Then in Ubuntu:

```bash
cd /mnt/c/Users/sanke/OneDrive/Documents/UFM_MSAI/CIS-553/Drivegaurd
bash host/build-local.sh
```

This foreground command runs the Docker build and mirrors all output to its timestamped
log. Check for an existing build session before starting another. Completed stages are cached
when a failed build is rerun. Cloud provisioning remains a later step.
