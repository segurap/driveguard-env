# driveguard-env

Autoware + AWSIM environment definitions pinned to the team's source inputs.
The default image builds configuration A; a standalone image variant builds B
from its own pins and lockfile. Source and instructions live here; compiled
images live in a container registry.

The DriveGuard scenario runner, tests and CI that run in this environment are in
[driveguard](https://github.com/segurap/driveguard).

## Runpod VNC image

For GitHub Container Registry publishing and Runpod deployment, see
[Publish to GHCR](docs/autoware-1.8.0/publish-to-ghcr.md). An existing image can be copied to
GHCR without rebuilding Autoware.

For a standalone B image, authenticate to GHCR and run `make build-vnc-b`, then
`make push-vnc-b-ghcr` on a Linux AMD64 Docker builder. See the guide for checks
and the Runpod settings. The default image build remains configuration A.

For the step-by-step CPU builder procedure and current validation status, see
[Build Autoware B on AWS and publish to GHCR](docs/autoware-1.8.0/build-on-aws.md).

For configuration A, the existing public Runpod image is:

```text
public.ecr.aws/n7n3k6p6/driveguard-env:vnc-latest
```

For the standalone B image used in the comparison session:

```text
ghcr.io/snkthk/driveguard-env:vnc-b-snapshot-20261115T162658Z
```

Deploy A and B on separate Pods for the documented comparison workflow. B's
verified immutable digest and private-registry authentication are documented in
[GHCR publishing](docs/autoware-1.8.0/publish-to-ghcr.md). A remains the team reference; B is
the older Autoware 1.8.0 release selected as the second source configuration.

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
| GPU | NVIDIA, 8 GB+ memory (AWSIM + Autoware use about 6.8 GB) |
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

DriveGuard code ([driveguard](https://github.com/segurap/driveguard)) goes in `./src` on the host. It appears in the container as `~/driveguard_ws/src`.

## Fault patches on RunPod

Inside the container, the environment directory is a **sibling of
`driveguard_ws`**. Keep the two fault patches in the environment directory.

```text
/home/dev/
├── driveguard-env/                  # Environment files and build-time patches
│   └── patches/launcher/autoware_launch/
│       ├── 0002-driveguard-lidar-input.patch
│       └── 0003-driveguard-gnss-input.patch
├── autoware/                       # Autoware source and installed packages
└── driveguard_ws/
    └── src/
        └── driveguard/              # DriveGuard checkout and CI setup
```

If transferring the patch files themselves, copy them to
`$HOME/driveguard-env/patches/launcher/autoware_launch/` inside the container.
For an already built RunPod image, you can repair the installed remaps using
only the updated DriveGuard checkout. Copying patch files into the environment
directory records the patch files there. Applying them to a built workspace
also requires updating its launch source and rebuilding the affected packages.

With AWSIM and Autoware stopped, run:

```bash
cd "$HOME/driveguard_ws/src/driveguard"
bash ci/setup_env.sh
python3 -m integration.setup_autoware_faults --check
```

For another built Autoware workspace, set `DRIVEGUARD_AUTOWARE_WS` for setup and
pass its path to `--workspace` for the check.

Image builds apply the patches during the Autoware source step, before
building Autoware. See the [patch inventory](patches/README.md) for what each
remap does.

## What's pinned

| Component | Version | Where it's set |
| --- | --- | --- |
| Autoware repo | `c200559` (2026-09-25) | `pins.env` |
| 31 source repos (autoware_universe 0.52.1, autoware_core 1.9.0, autoware_launch 0.52.0, ...) | exact commits | `autoware.lock.repos` |
| DriveGuard fixes and fault remaps on top of those commits | 4 patches | `patches/` (see `patches/README.md`) |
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

## Configuration comparison: standalone images or a second workspace

The DriveGuard scenario runner can compare two Autoware configurations (Gantt 4.3, FR-03/FR-13).
Configuration A is the **team reference snapshot** at
`c2005594240cc60d7e143f4ddbbb5d266a8ee019`: Core **1.9.0**, Universe **0.52.1**,
and Launch **0.52.0**, selected by `pins.env` and `autoware.lock.repos`. Those
component tags were verified against their pinned commits; the top-level A
commit has no exact release-tag match. This is not an assertion that the whole
A configuration is an overall "Autoware 1.9.0" release. See the
[source-tag lookup receipt](docs/autoware-1.8.0/verification/source-versions.txt).

Configuration B is **Autoware release 1.8.0**
(core 1.8.0, universe 0.51.0, launch 0.51.0), pinned in `pins-b.env` and `autoware-b.lock.repos`.

The completed comparison used **separate A/B images and Pods**. B was built on
an EC2 CPU builder, published to GHCR, and then run on a GPU. Use
[the standalone B build guide](docs/autoware-1.8.0/build-on-aws.md) for that path; it runs all
installation stages and does not require A's image. The separate `driveguard`
repo owns the runner, recorded-run wrapper, scenario evidence, and comparison
reports. Its `docs/driveguard_config_compare/gpu-runbook.md` coordinates the four runs.

### Alternative: build B alongside A in one container

This optional path creates a second colcon workspace at `~/autoware-b`. Verify
that the container already has B's required system dependencies and enough
storage before using it. The submitted comparison did not use this build path.

```bash
cd ~/driveguard-env
AUTOWARE_DIR=$HOME/autoware-b PINS_FILE=$PWD/pins-b.env LOCK_FILE=$PWD/autoware-b.lock.repos \
  bash scripts/install.sh clone
AUTOWARE_DIR=$HOME/autoware-b PINS_FILE=$PWD/pins-b.env LOCK_FILE=$PWD/autoware-b.lock.repos \
  bash scripts/install.sh source
AUTOWARE_DIR=$HOME/autoware-b PINS_FILE=$PWD/pins-b.env LOCK_FILE=$PWD/autoware-b.lock.repos \
  bash scripts/install.sh build
```

This alternative omits `deps`, `sim`, and `config` and reuses baseline assets;
additional dependency compatibility checks may still be necessary. Earlier
30-40 GB/about-an-hour estimates were planning estimates, not a measured
standalone build duration. The existing `patches/` apply cleanly to
the 1.8.0 components (verified against core 1.8.0 and launch 0.51.0). AWSIM, the map, and the
CenterPoint models are shared; the first config B launch builds its own TensorRT engines.

To launch configuration B manually: `AUTOWARE_DIR=$HOME/autoware-b autoware_LTerm2`. The scenario
runner selects it with `--stack-config autoware-b`, which sets `AUTOWARE_DIR` for the launcher.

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
