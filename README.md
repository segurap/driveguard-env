# driveguard-env

One container with Autoware + AWSIM at the exact versions on the team's reference machine.
Clone, run two scripts, and you get the same setup I have, built on your own machine.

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

## Every day

```bash
bash host/host-up.sh                 # on the host, after each login/reboot: multicast, buffers, display, GPU check
docker exec -it driveguard-dev bash  # one shell per program
autoware_LTerm1                      # terminal 1: AWSIM; wait for the Shinjuku scene
autoware_LTerm2                      # terminal 2: Autoware (waits for AWSIM)
```

The first Autoware launch builds TensorRT engines for your GPU (a few minutes). They're kept in the
`autoware_data` volume, so later launches are fast.

DriveGuard code goes in `./src` on the host. It appears in the container as `~/driveguard_ws/src`.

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
