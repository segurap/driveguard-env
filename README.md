# driveguard-env

One container with Autoware + AWSIM at the exact versions on the team's reference machine.
Clone, run two scripts, and you get the same setup I have, built on your own machine.

## Runpod VNC image

Use this public image when creating the DriveGuard GPU Pod:

```text
public.ecr.aws/n7n3k6p6/driveguard-env:vnc-latest
```

The image runs on Runpod, not on macOS. A Mac connects to the running Pod as a VNC client; see
[Run on Runpod](#run-on-runpod) below for the Pod settings and connection instructions.

For an AWS EC2 GPU build and headless VNC deployment, see
[Build and run DriveGuard on AWS](docs/build-on-aws.md).

To upload the VNC image to Amazon ECR, see the [ECR publishing section](docs/build-on-aws.md#11-publish-the-vnc-image-to-amazon-ecr)
in the AWS guide.

For an automated EC2 build/publish launch, see the [EC2 builder launcher](docs/build-on-aws.md#12-launch-an-ec2-builder-with-secret-injection).

## Build/publish versus run

These are separate operations:

1. **Build and publish:** Build the image on a native Linux/AMD64 Docker
   builder and push it to ECR. An NVIDIA GPU is not required for this step.
   Use `make build-vnc` and `make push-vnc-ecr`.
2. **Run and validate:** Pull or start the image on a Linux host with an
   NVIDIA GPU, NVIDIA drivers, and the NVIDIA Container Toolkit. AWSIM, GPU
   rendering, TensorRT engine generation, RViz acceleration, and the VNC Xorg
   display require this runtime environment.

`host/build.sh` is a convenience script for a GPU workstation: it checks the
NVIDIA runtime, builds the standard image, and starts the standard container.
Do not use it as the CPU-only ECR publishing path. For a build-only machine,
use the Makefile targets directly and push the resulting image to ECR.

## Requirements

| What | Minimum |
| --- | --- |
| GPU | NVIDIA; 8 GB+ recommended for the team's full AWSIM + Autoware reference setup (reported use about 6.8 GB). Lower-memory local setups require measurement. |
| Host OS | Ubuntu 22.04 or 24.04 (the container is always 22.04) |
| Disk | About 60 GB free for Docker |
| RAM | 16 GB+ (the Autoware build peaks around 9 GB) |

## One-time host setup

1. **NVIDIA driver.** `nvidia-smi` must work on the host. Docker can't install the driver.
2. **Docker Engine + compose plugin:** https://docs.docker.com/engine/install/ubuntu/
3. **NVIDIA Container Toolkit:** https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html, then register it with Docker:
   ```bash
   sudo nvidia-ctk runtime configure --runtime=docker
   sudo systemctl restart docker
   ```
4. **Build and start the container** (about 2 hours the first time; leave it running):
   ```bash
   git clone <this repo> driveguard-env && cd driveguard-env
   bash host/build.sh
   ```

## Docker image builds

The image is built on a native `linux/amd64` Docker engine. Building does not require an NVIDIA GPU, but running
and validating the standard or VNC image requires an x86-64 Linux host with an NVIDIA driver and NVIDIA Container
Toolkit. The Makefile rejects non-native builders so the CUDA/Autoware compilation is not accidentally run under
CPU emulation.

```bash
make build          # driveguard-dev:latest
make build-vnc      # driveguard-dev-vnc:latest (Runpod/VNC variant)
make build-all      # both images
make check          # shell and Compose validation
make run-standard   # start the standard host-X11 service
VNC_PASSWORD=12345678 make run-vnc  # start the VNC service locally
```

The public image shown at the top of this README uses `vnc-latest` for the current build. Immutable builds use a
Git-based tag such as `vnc-5799044`; use an immutable tag when a deployment must remain reproducible.

Publish the VNC image after building it on Linux. Push both an immutable tag and `vnc-latest` when making a new
build available:

```bash
make push-vnc PUSH_IMAGE=public.ecr.aws/n7n3k6p6/driveguard-env:vnc-5799044
make push-vnc PUSH_IMAGE=public.ecr.aws/n7n3k6p6/driveguard-env:vnc-latest
```

On an NVIDIA Linux host, build the real VNC image with `make build-vnc`, start it with
`VNC_PASSWORD='replace' make run-vnc`, then verify GPU injection with
`docker exec driveguard-dev-vnc nvidia-smi`. CUDA, TensorRT, VirtualGL, RViz and AWSIM must be validated on Linux
or Runpod with an NVIDIA GPU.

The VNC image defaults to `ENABLE_VNC=1`; the standard image keeps VNC disabled. Classic VNC authentication
accepts at most eight characters, so the entrypoint rejects longer passwords instead of silently truncating them.
The VNC desktop uses XFCE. If Runpod does not mount NVIDIA's Xorg module, the first VNC start downloads only the
display files matching the host driver from NVIDIA; allow outbound access to `download.nvidia.com` for that start.
The configured output mode is set to `VNC_GEOMETRY` (default `1920x1080`), not just the virtual framebuffer size.
The VNC service has a health check for the X display and TCP port 5901. Set `VNC_START_APPS=1` to start RViz
automatically. Set `VNC_START_AWSIM=1` only when AWSIM should start with the container; otherwise launch it with
`autoware_LTerm1`. Autoware must still be launched only after AWSIM has loaded its scene and is publishing sensors.
`autoware_LTerm2` disables the AWSIM sensor kit's unused physical Velodyne/Nebula UDP driver before launching
Autoware. It does **not** disable AWSIM's simulated lidar or Autoware's point-cloud preprocessing. If AWSIM's
RobotecGPULidar reports an unrecoverable error and stops publishing, AWSIM itself must be restarted; disabling
the unused hardware driver does not prevent that separate simulator failure.

The VNC packages are installed after the shared Autoware/AWSIM layers. Build the standard image first with
`make build`, then `make build-vnc`; Docker reuses the expensive core layers and only adds the VNC-specific tail.

## Run on Runpod

Create a Runpod Pod or template with these settings:

| Setting | Value |
| --- | --- |
| Container image | `public.ecr.aws/n7n3k6p6/driveguard-env:vnc-latest` |
| Container architecture | `linux/amd64` |
| Exposed port | `5901/tcp` (TCP, not HTTP) |
| `ENABLE_VNC` | `1` |
| `VNC_PASSWORD` | A non-empty secret; do not commit it |
| `ENABLE_VIRTUALGL` | `0` (VNC attaches directly to the NVIDIA X display) |
| `VNC_GEOMETRY` | Optional, for example `1920x1080` |

Select an NVIDIA GPU and deploy the Pod. The image entrypoint starts an Xorg-backed VNC server on container port
`5901`; AWSIM and RViz share the same NVIDIA-backed display and therefore appear together in the VNC desktop. Runpod
assigns a public IP and external TCP port; find the mapping for container port `5901` in the Pod's **Connect**
panel. Do not use Runpod's HTTPS proxy URL for this port because VNC is a raw TCP protocol.

### Connect from macOS

The DriveGuard image continues to run on Runpod; the Mac is only the VNC client. In the commands below, replace
`PUBLIC_IP` and `EXTERNAL_PORT` with the TCP endpoint shown by Runpod.

Using the VNC client built into macOS:

```bash
open "vnc://PUBLIC_IP:EXTERNAL_PORT"
```

Enter the `VNC_PASSWORD` configured on the Pod when prompted. Alternatively, install TurboVNC Viewer on the Mac
and connect to `PUBLIC_IP:EXTERNAL_PORT`; TurboVNC Viewer is useful if macOS Screen Sharing has compatibility or
performance problems. Stop the Pod when it is not in use to avoid GPU charges.

Known image and Runpod-template follow-ups are tracked in
[`docs/runpod-vnc-followups.md`](docs/runpod-vnc-followups.md).

## Every day

```bash
bash host/host-up.sh                 # on the host, after each login/reboot: multicast, buffers, display, GPU check
docker exec -it driveguard-dev bash  # one shell per program
autoware_LTerm1                      # terminal 1: AWSIM; wait for the Shinjuku scene
autoware_LTerm2                      # terminal 2: Autoware (waits for AWSIM)
```

The first Autoware launch builds TensorRT engines for your GPU (a few minutes). They're kept in the
`autoware_data` volume, so later launches are fast.

For an unattended cloud run using the same image without VNC, see
[`docs/headless-run.md`](docs/headless-run.md). It starts a GPU-backed virtual
display without XFCE or a VNC server and records AWSIM camera video or images.

DriveGuard code goes in `./src` on the host. It appears in the container as `~/driveguard_ws/src`.

### Local WSL development

We are developing on the RTX 4050 laptop first, then migrating the same pinned container
to a cloud GPU host. The table above describes the team's reference setup; it is not an
Autoware-wide hardware eligibility gate. Runtime capacity is determined by actual tests.

`host/setup-wsl.sh` installs Docker Engine and the NVIDIA container runtime inside Ubuntu
22.04 WSL as root. It does not install Linux NVIDIA drivers or modify Windows memory limits.
Build with `docker compose -f docker-compose.yml -f docker-compose.local.yml build` to use
two package workers and two compiler jobs. This changes build concurrency, not the
Autoware models, algorithms or software pins. Use the base compose file for cloud defaults.
See [local-to-cloud plan](docs/local-to-cloud.md) for the validation sequence.
The Linux AWSIM binary failed Vulkan initialization in this WSL environment; see
[graphics findings](docs/wsl-graphics-investigation.md). A Windows-native URP player now
builds with Unity 6000.6.7f1 and passed a 60-second GPU/RGL/ROS 2 startup check with Cyclone DDS.
Windows-to-WSL clock and LiDAR reception also passed over localhost TCP with the firewall
unchanged. Sustained operation, multi-process Autoware integration and the manual baseline remain unverified.
See the [Windows AWSIM runbook](docs/windows-awsim.md) for commands and evidence.

### One Python setup entry point

From the repository root in VS Code's PowerShell terminal:

```powershell
python setup.py --plan           # Preview without making changes
python setup.py                  # Run the implemented setup chain
```

This entry point uses the existing repository helpers for Python dependencies/checks,
Unity prerequisites, AWSIM source/map, WSL Docker/NVIDIA tooling, the Autoware image,
Windows AWSIM build, a bounded startup check and a localhost TCP DDS sensor check. It prints each command and saves
`state.json` and `console.log` under `artifacts/setup/<timestamp>/`.
The full run can download large assets, install packages and build both environments.
Unity sign-in/license activation and an existing Ubuntu 22.04 WSL distribution are manual
prerequisites. Missing Unity setup stops with instructions rather than requesting credentials.

```powershell
python setup.py --from-stage windows-build  # Resume at a stage
python setup.py --only startup              # Check an existing Windows build
python setup.py --only dds                  # Verify Windows -> container clock/LiDAR over localhost TCP
python setup.py --only autoware-bridge      # New candidate bridge check; two independent UDP receivers
python setup.py --only autoware-startup     # Prepared bounded stack startup; no route/engage requests
python setup.py --watch                     # Follow background setup in another terminal
```

The terminal progress bar counts completed stages and shows the active stage, elapsed
time and time since the last output. It keeps updating while a command is quiet; it does
not invent a percentage or ETA for Unity/Docker work. Live command output stays visible.
For background setup, leave `python setup.py --watch` open in VS Code PowerShell. It
follows the latest run's `progress.json`, displays the current command and log directory,
and flags stale heartbeats. Watching starts no setup work; Ctrl+C stops only the watcher.
Redirected output uses periodic progress lines instead of terminal cursor updates.

Completed stages are recorded, not automatically skipped on later runs. Use `--from-stage`
to resume deliberately. `--distro`, `--editor` and `--build-manifest` override defaults.
Keep the repository helpers: this Python script orchestrates them. The DDS stage keeps
the firewall unchanged and stops its player/receiver after capturing evidence. Sustained
delivery, integration with the multi-process Autoware launch and the manual driving baseline remain unfinished.

The user-run sustained test and TCP-to-UDP bridge check with two independent receiver
processes have passed; see [transport instructions](config/dds/README.md).
A persistent Autoware session and vehicle-command delivery remain unverified. Do not launch Autoware against
the old UDP configuration or reuse the bounded receiver's fixed TCP port in every process.

## DriveGuard MVP status

This repository provides the pinned Autoware/AWSIM environment and the first stack-neutral
`driveguard_core` slice: YAML scenario parsing/validation and simulator-evidence evaluation.
ROS 2 orchestration, stack adapters, live fault relays, results persistence, and CI are still
pending. See [docs/phase2-alignment.md](docs/phase2-alignment.md) for the report-to-code status
and [docs/implementation-plan.md](docs/implementation-plan.md) for component responsibilities,
sequencing, acceptance gates, open decisions, and risks.

Track execution in [docs/project-tracker.md](docs/project-tracker.md): phase gates, detailed
tasks, dependencies, current blockers, and verification evidence. Start with Phase 0 to
establish local test and package-install checks, then qualify the GPU environment.
Follow [docs/phase1-runbook.md](docs/phase1-runbook.md) for host qualification, live
interface capture and the first manual baseline; record discoveries in
[docs/runtime-interfaces.md](docs/runtime-interfaces.md).

## Offline core development

The core requires Python 3.10+ and runs without ROS, Docker, or a GPU. Python 3.10
is the ROS Humble integration target; local checks have also been run on Windows
with Python 3.13.5. Python 3.10/container qualification remains pending.

Create a virtual environment from the repository root:

```bash
python -m venv .venv
# Ubuntu:
source .venv/bin/activate
# Windows PowerShell instead:
# .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pip install --no-build-isolation --no-deps -e ./src/driveguard_core
python scripts/check.py
```

The check command runs Ruff, the core tests, builds a wheel, then installs it in a
temporary environment outside the checkout. It verifies the installed module, ament
resource marker, package metadata, and bundled baseline YAML. The smoke check reuses
the development environment's PyYAML dependency and needs no additional downloads.
The sample route remains illustrative until its coordinates are validated in AWSIM.
Direct dependencies are pinned in `requirements-dev.txt`; this is not a full transitive lock.

## What's pinned

| Component | Version | Where it's set |
| --- | --- | --- |
| Autoware repo | `c200559` (2026-09-25) | `pins.env` |
| 31 source repos (autoware_universe 0.52.1, autoware_core 1.9.0, autoware_launch 0.52.0, ...) | exact commits | `autoware.lock.repos` |
| DriveGuard fixes on top of those commits | 2 patches | `patches/` (see `patches/README.md`) |
| ROS 2 Humble, CUDA 12.8, TensorRT 10.8 | set by Autoware's Ansible at the pinned commit | `pins.env` |
| CenterPoint models | v3.0 (Ansible's v4.1 fails with universe 0.52.1) | `pins.env` |
| AWSIM | v2.0.1 Lightweight, checksum verified | `pins.env` |
| Shinjuku map | v2.0.0, checksum verified | `pins.env` |

Ubuntu and ROS apt packages are not locked, so a later build may get slightly newer system packages.

## Bumping a pin

Change `pins.env`, `autoware.lock.repos` or `patches/` in a PR, then everyone re-runs `bash host/build.sh`.
After a lock-file bump, check each patch still applies (the build fails if one doesn't) and drop any that upstream fixed.
To regenerate the lock file from a working checkout: `cd ~/autoware && vcs export --exact src > autoware.lock.repos`.
If the models changed, also delete the old models volume first: `docker compose down && docker volume rm driveguard-env_autoware_data`.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `nvidia-smi` in the container: `Failed to initialize NVML: Unknown Error` | The host ran `systemctl daemon-reload`, which revokes GPU access. On the host: `docker restart driveguard-dev` |
| AWSIM: `Authorization required, but no authorization protocol specified` | On the host: `xhost +local:` (`host-up.sh` does this) |
| ROS 2 nodes don't see each other | On the host: `sudo ip link set lo multicast on` after every reboot (`host-up.sh` does this) |
| AWSIM renders on the Intel GPU / very slow | The launch script sets `__NV_PRIME_RENDER_OFFLOAD=1 __VK_LAYER_NV_optimus=NVIDIA_only`; start AWSIM with `autoware_LTerm1` |
| Autoware dies at launch: `centerpoint_tiny_ml_package.param.yaml` missing | CenterPoint v3.0 swap didn't run: `bash ~/driveguard-env/scripts/install.sh sim` |
| Build stage failed | Fix and re-run `bash host/build.sh`; Docker resumes from the failed stage |
| Pressing Ctrl+C killed the wrong program | Use one terminal per program; Ctrl+C only in the one you want to stop |

The same setup can also be installed without Docker on a plain Ubuntu 22.04 machine: `bash scripts/install.sh all`
(host steps 1 and the `host-up.sh` checks still apply).
