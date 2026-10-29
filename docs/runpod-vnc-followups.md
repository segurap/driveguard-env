# Runpod VNC image follow-ups

## 2026-10-18 live Pod findings incorporated in the next image

- XFCE provides a more usable desktop than Openbox in TurboVNC Viewer. The Xorg output mode must be set with
  `xrandr`; declaring a 1920x1080 virtual framebuffer alone left a 1024x768 desktop centered in it.
- Runpod exposed the A40 and NVIDIA 595.91.07 compute/GL libraries but omitted `nvidia_drv.so` and the matching
  Xorg GLX server extension. The VNC entrypoint now obtains only those display files from NVIDIA for the host
  driver version. This is a runtime download, so it does not rebuild Autoware/AWSIM layers.
- The AWSIM sensor kit launched an unnecessary physical Velodyne/Nebula UDP driver with broadcast host IP,
  producing a configuration error. `autoware_LTerm2` now disables that hardware connection and uses loopback,
  while retaining AWSIM's simulated lidar and Autoware's point-cloud preprocessing.
- Later, AWSIM's RobotecGPULidar hit an unrecoverable `Resource temporarily unavailable` error and stopped
  publishing simulated lidar. This made autonomous mode unavailable despite a set route. The hardware-driver
  change above is **not** a proven fix for this separate AWSIM failure; AWSIM must be restarted after it occurs.

The remainder of this file records the earlier Pod investigation and may describe its older Openbox workaround.

These notes record gaps found while testing
`public.ecr.aws/n7n3k6p6/driveguard-env:vnc-latest` on Runpod on 2026-10-16. Do not put runtime
passwords, private keys, or other secrets in this file.

## Observed behavior

- The image contains TurboVNC, VirtualGL, ROS 2 Humble, Autoware, AWSIM, CUDA 12.8, and TensorRT 10.
- NVIDIA GPU injection works; the test Pod exposed an NVIDIA A40 to `nvidia-smi`.
- The image defaults to `ENABLE_VNC=0`. When Runpod does not provide `ENABLE_VNC=1`, the entrypoint
  skips VNC startup and runs the default `sleep infinity` command.
- The tested Pod did not receive `ENABLE_VNC`, `ENABLE_VIRTUALGL`, `DISPLAY_NUM`, `VNC_PORT`,
  `VNC_GEOMETRY`, `VNC_DEPTH`, or `VNC_PASSWORD`. Consequently, it had no VNC session, X display,
  Openbox process, or listener on port 5901.
- The VNC entrypoint now uses `x11vnc` against the NVIDIA-backed Xorg display instead of creating a
  second TurboVNC X server. This keeps AWSIM (Vulkan) and RViz on one visible desktop and avoids the
  extra VirtualGL display-copy path.
- The TurboVNC display renders with Mesa llvmpipe. `vglrun` fails with `Could not open display :0`
  because the Pod has no GPU-backed X server on display `:0` and no `VGL_DISPLAY` configuration.
  `nvidia-smi` and the NVIDIA device nodes work, but that alone does not provide accelerated OpenGL
  for RViz or AWSIM inside VNC.
- A temporary headless Xorg server was successfully started on `:0` by selecting the assigned GPU's
  PCI bus ID, explicitly adding `/usr/lib/x86_64-linux-gnu/nvidia/xorg` to Xorg's module path, and
  using `AllowEmptyInitialConfiguration`. With NVIDIA driver 570, `UseDisplayDevice "None"` had to
  be omitted. `DISPLAY=:1 VGL_DISPLAY=:0 vglrun glxinfo -B` then reported the NVIDIA A40 and OpenGL
  4.6, and RViz used the GPU successfully.
- Classic VNC password storage truncates passwords to eight characters. The runtime configuration
  and documentation should make this clear or select a stronger supported TurboVNC security mode.
- Openbox reports missing PyXDG/menu integration, and `xterm` reports a missing legacy fixed font.
  These do not prevent the manually started desktop from running but should be cleaned up.
- The image does not install or start OpenSSH. Port 22 is not declared, no `sshd` is listening, and
  direct TCP SSH cannot work solely by exposing port 22. Runpod's SSH proxy still provides a shell.
- The published image metadata does not declare port 5901. Runpod can still map it when the template
  explicitly exposes `5901/tcp`, but declaring it would make the image's intended interface clearer.
- The image runs as `dev`, not `root`. The Runpod SSH proxy session therefore also opens as `dev`.
- RViz and AWSIM are installed but do not start automatically. The default command is intentionally
  `sleep infinity` after VNC initialization.

## Build and template improvements

- [ ] Make the VNC-specific image default to `ENABLE_VNC=1`; keep the standard image VNC-disabled.
- [x] Replace the separate TurboVNC display with an Xorg-backed `x11vnc` server so both GUI
  applications share the NVIDIA display.
- [ ] Cover the Xorg-backed VNC entrypoint with an actual image startup test.
- [x] Configure and start a headless NVIDIA X server, derive the PCI bus ID from the assigned GPU,
  and export that display directly through VNC.
- [ ] Review TurboVNC authentication options and document the eight-character limitation if classic
  VNC authentication remains in use.
- [ ] Install the small desktop dependencies needed to eliminate the Openbox PyXDG/menu and xterm
  font warnings.
- [ ] Add `EXPOSE 5901/tcp` to document the VNC interface in the image metadata.
- [ ] Keep `VNC_PASSWORD` runtime-only. Fail with a clear message when VNC is enabled without a
  password; never bake a password into an image or template committed to Git.
- [ ] Add a container health check that verifies the X display and port 5901.
- [ ] Add a maintained Runpod template with `5901/tcp`, `ENABLE_VNC=1`, `ENABLE_VIRTUALGL=0`, and
  the display/geometry defaults. Supply `VNC_PASSWORD` through a Runpod secret.
- [ ] Decide whether direct TCP SSH is required in addition to Runpod's SSH proxy. If it is, install
  `openssh-server`, use public-key authentication only, explicitly choose the permitted user, bind
  `sshd` to `0.0.0.0:22`, and supervise both SSH and the VNC workload. Do not enable password-based
  root login.
- [ ] Add an automated Runpod smoke check for `nvidia-smi`, `vncserver -list`, `DISPLAY=:1 xdpyinfo`,
  the port 5901 listener, VirtualGL, ROS, Autoware, and the AWSIM assets.

## Existing-Pod workaround

Environment variables cannot be added to an already-running PID 1. Either update the Runpod template
and redeploy, or start a second instance of the VNC entrypoint inside the Pod with the required variables.
The latter is temporary and must be repeated after the Pod restarts.

On the tested Pod, the working temporary configuration consisted of:

- TurboVNC display `:1`, listening on `0.0.0.0:5901` at 1920x1080.
- A custom Openbox startup script passed through `vncserver -xstartup`.
- A headless NVIDIA Xorg server on `:0` using the container-assigned GPU.
- `DISPLAY=:1` and `VGL_DISPLAY=:0` for interactive shells and GPU-backed GUI applications.
- An xterm and GPU-backed RViz process left running in the VNC desktop.

This state survives an SSH proxy disconnect but does not survive a Pod restart.

### Preflight validation on the tested Pod

`autoware_LTerm1` starts successfully when the RunPod-only missing `lo` multicast
flag and hidden `net.core.rmem_max` sysctl are reported as warnings. ROS 2
discovery remains functional and exposed `/clock`, lidar, GNSS, IMU, camera, and
vehicle-status topics. The launcher change is in
`scripts/launch/autoware_common.sh`; normal hosts remain strict about these
network prerequisites.

The full Autoware graph also needed an explicit CycloneDDS auto-participant
range on the restricted pod. Without it, RViz repeatedly crashed with
`Failed to find a free participant index for domain 0`; setting
`ParticipantIndex=auto` and `MaxAutoParticipantIndex=99` in `cyclonedds.xml`
allowed RViz to start alongside the Autoware components.
