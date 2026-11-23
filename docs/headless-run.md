# Run AWSIM and Autoware without VNC

AWSIM needs a GPU-backed X display for its camera and scene rendering, but it
does not need a physical monitor, XFCE, RViz, or a VNC server. The existing VNC
image contains NVIDIA Xorg and the required graphics libraries. Set
`ENABLE_HEADLESS_DISPLAY=1` and `ENABLE_VNC=0` to start only the virtual display.
Do not use Unity's `-nographics` option for an Autoware run that needs camera
images for traffic-light recognition.

The updated `start_vnc_optional.sh` can also be copied into an existing Pod and
run from its checkout without rebuilding the image. The container must already
have the VNC image's Xorg packages. On a new Pod, start the display before
AWSIM:

```bash
ENABLE_VNC=0 ENABLE_HEADLESS_DISPLAY=1 \
  bash ~/driveguard-env/scripts/start_vnc_optional.sh sleep infinity
```

Keep that shell open. In another shell, check `xdpyinfo -display :0`, then run
`autoware_LTerm1`. After AWSIM publishes LiDAR and camera images, run
`autoware_LTerm2 rviz:=false` in a third shell. The launch scripts retain the
GPU preflight and bounded OpenMP thread pools.

The first launch on a given GPU may build three TensorRT models: the fine
detector, the car traffic-light classifier, and the pedestrian traffic-light
classifier. Verify that all three engine files exist under
`~/autoware_data/ml_models/traffic_light_*` and that
`/perception/traffic_light_recognition/traffic_signals` publishes before
engaging. A route, initial pose, and autonomous engage can then be submitted
through ROS 2 without RViz. The saved example poses are in
[`initial-goal-pose.md`](initial-goal-pose.md).

## Record pictures and video

For the configuration-comparison workflow, use the separate `driveguard` repo's
`docs/driveguard_config_compare/recording-guide.md` and `docs/driveguard_config_compare/gpu-runbook.md`. Its Linux
supervisor owns scenario/recording startup and shutdown, and the optional Windows
wrapper stages helpers and downloads verified compact archives. The standalone
commands below are useful when capturing an already running manual session.

The AWSIM camera publishes `/sensing/camera/traffic_light/image_raw`. To save a
5 FPS MP4 and one PNG per second, run in another Pod shell:

```bash
python3 ~/driveguard-env/scripts/record_ros_camera.py \
  --output-dir ~/driveguard-recordings/run-001 --fps 5 --png-every 5
```

Press Ctrl+C to close the MP4 cleanly. This is the vehicle's traffic-light
camera view. The script requires the ROS 2 Python packages, OpenCV, and
`cv_bridge`, which are present in the current image.

Use a fresh output directory each time. The current repository recorder also
writes per-frame `timing.jsonl`; an older image may contain an earlier recorder.
The DriveGuard wrapper stages the current helper for new supervised runs without
rebuilding Autoware. These MP4s and PNGs are presentation evidence, not a ROS bag
or an interactive simulation replay.

For an overview of the AWSIM window, FFmpeg can capture the virtual display
without VNC. Check its dimensions with `xdpyinfo -display :0` first:

```bash
ffmpeg -f x11grab -framerate 10 -video_size 1920x1080 -i :0.0 \
  -c:v libx264 -preset veryfast -crf 26 ~/driveguard-recordings/scene.mp4
```

Use the actual X display dimensions in `-video_size`. The camera recording
shows received sensor images; the X display recording depends on where the
AWSIM window is placed.
