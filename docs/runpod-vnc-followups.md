# Runpod VNC image follow-ups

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
- After supplying those variables manually, TurboVNC 3.1.1 rejected the entrypoint argument
  `-localhost no` as an unrecognized option. In this version, `-localhost` is a flag that restricts
  the listener to loopback; omitting it permits the Runpod TCP mapping. The checked-in entrypoint
  therefore cannot currently start VNC successfully.
- A manual VNC start used `/opt/TurboVNC/bin/xstartup.turbovnc` rather than the entrypoint-generated
  `~/.vnc/xstartup`, so Openbox did not start. The build needs to install the startup file at the
  TurboVNC 3.1.1-supported path or explicitly select the desired startup script.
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
- [ ] Replace the invalid `-localhost no` argument with TurboVNC 3.1.1-compatible listener
  configuration and cover it with an actual startup test.
- [ ] Install/use the Openbox startup script under the filename expected by TurboVNC 3.1.1 and
  verify that both Openbox and a terminal are visible after startup.
- [ ] Configure and start a headless NVIDIA X server (or adopt a tested EGL-based approach), point
  VirtualGL at it, and verify that `DISPLAY=:1 vglrun glxinfo -B` reports the NVIDIA GPU rather than
  llvmpipe before considering RViz/AWSIM GPU acceleration supported. Derive the PCI bus ID from the
  GPU assigned to the container; do not hard-code the bus ID observed on one Pod.
- [ ] Review TurboVNC authentication options and document the eight-character limitation if classic
  VNC authentication remains in use.
- [ ] Install the small desktop dependencies needed to eliminate the Openbox PyXDG/menu and xterm
  font warnings.
- [ ] Add `EXPOSE 5901/tcp` to document the VNC interface in the image metadata.
- [ ] Keep `VNC_PASSWORD` runtime-only. Fail with a clear message when VNC is enabled without a
  password; never bake a password into an image or template committed to Git.
- [ ] Add a container health check that verifies the X display and port 5901.
- [ ] Add a maintained Runpod template with `5901/tcp`, `ENABLE_VNC=1`, `ENABLE_VIRTUALGL=1`, and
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
