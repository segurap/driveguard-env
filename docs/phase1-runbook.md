# Phase 1 — qualify environment and capture baseline

Current direction (2026-10-26): develop locally, measure actual capacity, migrate to cloud
later. Docker/NVIDIA runtime are installed and the GPU container smoke test passes. Earlier
reference-profile measurements are in [host-qualification.md](host-qualification.md), not
a hard gate against local work. Follow [local-to-cloud.md](local-to-cloud.md). A/B configurations are in
[config/autoware](../config/autoware/README.md), with runtime application still pending.

Phase 1 remains open until a supported host completes a manual route and the interface
record has real evidence. These steps prepare that gate; they do not claim it has passed.

Current P1-06 procedure: [manual baseline preparation](p1-06-baseline.md). The
older host/setup snapshots below are historical; follow current tracker acceptance.

## Current editing host (2026-10-24)

Read-only inspection found Windows 11 Home (10.0.26300), NVIDIA RTX 4050 Laptop GPU,
6141 MiB VRAM, driver 581.32, 16,208,592 KiB usable RAM (about 15.5 GiB), and an
Ubuntu-22.04 WSL2 distribution that was stopped. Docker was not on the Windows PATH;
its presence inside WSL has not been checked. The checkout filesystem has 480.5 GiB free;
Docker's actual storage capacity remains unverified.
This GPU falls below the project's 8 GB VRAM minimum. This machine is not qualified;
do not spend the full build expecting it to meet the reference profile. WSL being installed
does not establish graphics, DDS, or container compatibility.

Raw local evidence: `artifacts/phase1/windows-host-2026-10-24/manifest.json` (ignored by Git).
Collector run completed eight checks; three Docker checks reported the executable missing.
Ruff and whitespace checks passed after adding the collector. This verifies collection on
Windows only; Linux/ROS runtime collection still needs the execution host.

## 1. Choose and inspect execution host (P1-01)

Use an Ubuntu 22.04/24.04 desktop with NVIDIA >=8 GB VRAM, >=16 GB RAM and >=60 GB
free on Docker's actual storage filesystem. Record operator, machine alias, date and access
method; credentials must stay outside the repository. A remote host needs an available
graphical desktop for AWSIM/RViz, not just an SSH session.

From the checkout on that host:

```bash
python3 scripts/collect_phase1.py host --output artifacts/phase1/host-01
```

Review every command result in `manifest.json`. Missing Docker/toolkit, driver failure,
insufficient memory/disk, or unavailable graphics remain failures. Check Docker's root
directory from `docker info` and free capacity there explicitly; the collector's checkout
disk value may be on a different filesystem. Collection never installs or changes anything.

## 2. Build and launch the pinned environment (P1-02)

Follow README host prerequisites, then run on the Ubuntu host:

```bash
mkdir -p artifacts/phase1
set -o pipefail
bash host/build.sh 2>&1 | tee artifacts/phase1/build.log
bash host/host-up.sh 2>&1 | tee artifacts/phase1/host-up.log
docker inspect driveguard-dev > artifacts/phase1/container.json
docker exec -it driveguard-dev bash
```

In container terminal 1, run `autoware_LTerm1` and wait for the scene. In container
terminal 2, run `autoware_LTerm2` and wait for initialization/TensorRT engine creation.
Save logs and image ID; do not treat a running container or listed topic as a working route.
Record actual Autoware HEAD and `vcs export --exact src` from `$HOME/autoware`, as well
as applied patches and any deviations from the repository pins.

## 3. Capture the live graph (P1-04 / P1-05)

The host checkout's `src` is mounted at `$HOME/driveguard_ws/src`. The collector is outside
that mount, so copy it explicitly from the Ubuntu host:

```bash
docker cp scripts/collect_phase1.py driveguard-dev:/tmp/collect_phase1.py
```

In a fresh container shell, source the ROS and Autoware installations, then capture:

```bash
source /opt/ros/humble/setup.bash
source "$HOME/autoware/install/setup.bash"
python3 /tmp/collect_phase1.py runtime \
  --output "$HOME/driveguard_ws/src/../phase1-runtime-01" \
  --topic /sensing/lidar/top/pointcloud_raw
```

The collector records node/topic/service/action lists and requested endpoint QoS details.
It attempts `/awsim` parameter discovery, but that node name is only a candidate: a failed
lookup must remain visible. The copied script cannot find repository pins automatically;
retain the host capture with this runtime capture. Copy runtime evidence back to the host:

```bash
docker cp driveguard-dev:/home/dev/driveguard_ws/phase1-runtime-01 artifacts/phase1/runtime-01
```

Read the graph; rerun with a new directory and repeated `--topic` / `--service` arguments
for discovered names. Inspect message/service definitions with `ros2 interface show TYPE`.
Capture representative messages, frame IDs, rates and time stamps separately with bounded
ROS CLI commands. The collector deliberately avoids automatic large point-cloud dumps.
Check `use_sim_time` on actual discovered nodes, and observe pause/reset behavior. Populate
[runtime-interfaces.md](runtime-interfaces.md), including unavailable collision/route signals.
Do not substitute a guessed signal or assume silence means no collision.

## 4. Select configurations (P1-03)

Record team-approved A/B configuration names, exact parameter/launch differences, hashes
and experimental hypothesis in the interface record. This can proceed alongside baseline
discovery, but comparison remains blocked until the choice is explicit.

## 5. Prove one manual baseline (P1-06)

1. Identify valid start/goal poses on the loaded Shinjuku map; record frame and yaw units.
   The existing sample YAML coordinates are illustrative and must not be used blindly.
2. Through the supported UI or discovered AD API, initialize localization, confirm readiness,
   set the route, request the supported autonomous mode and engage. Record exact commands,
   requests/responses or UI steps for future adapter implementation.
3. Capture independent simulator pose/speed, collision and completion evidence, alongside
   stack diagnostics. Record the reset/start/completion times and clock domain.
4. Save logs and a short outcome note, including failures and interventions. Any manual stop
   is an intervention, not autonomous success. Repeat from a reset state to check repeatability.
5. Replace sample coordinates only after verification; attach scenario/configuration hashes
   and evidence paths. A screenshot alone is insufficient to establish every scoring signal.

## 6. Map the relay path and close the gate (P1-07)

Use live publishers/subscribers and expanded launch configuration to map GNSS and LiDAR
paths. Document proposed remaps and all intended downstream consumers. Verify no bypass
when a pass-through relay is later wired; do not add active faults during this baseline.

Close Phase 1 only with: qualified host evidence, pinned build/launch logs, reviewed live
interface record, simulator-ground-truth availability, validated route and repeatable manual
steps, plus the A/B decision. Keep unresolved evidence gaps in the tracker. Large logs/bags
belong in external artifact storage; commit concise summaries and references only.
