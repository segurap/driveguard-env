#!/usr/bin/env bash
# Prepared launcher; requires a separately running, command-enabled transport session.
set -eo pipefail
: "${DRIVEGUARD_SESSION_DIR:?Set this to an active bridge session directory inside the container}"
session="$DRIVEGUARD_SESSION_DIR"
test -f "$session/udp.xml" && test -f "$session/bridge.json"
# Refuse stale or receive-only sessions; do not silently launch against a short test that exited.
validate_bridge() {
python3 - "$session/bridge.json" "$session/bridge.py" <<'PY'
import json, os, sys, time
from pathlib import Path
data = json.loads(Path(sys.argv[1]).read_text())
receive_only = os.environ.get('DRIVEGUARD_ALLOW_RECEIVE_ONLY') == '1'
if data.get('status') != 'running':
    raise SystemExit('A live bridge is required.')
if data.get('commands_enabled') != (not receive_only):
    raise SystemExit('Bridge command-forwarding state does not match the explicit launch profile.')
if time.monotonic() - data.get('updated_monotonic', 0) > 15:
    raise SystemExit('Bridge heartbeat is stale.')
pid = data['process_id']
os.kill(pid, 0)
command = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
expected_flag = b'--enable-commands'
if (str(Path(sys.argv[2])).encode() not in command
        or (expected_flag in command) != (not receive_only)):
    raise SystemExit('Bridge process does not match this session.')
PY
}
validate_bridge
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export ROS_DOMAIN_ID=43
export ROS_LOCALHOST_ONLY=0
export CYCLONEDDS_URI="file://$session/udp.xml"
export LD_LIBRARY_PATH="/usr/local/cuda/lib64:/opt/acados/lib:${LD_LIBRARY_PATH:-}"
source /opt/ros/humble/setup.bash
source "$HOME/autoware/install/setup.bash"
if [[ -n "${DRIVEGUARD_TENSORRT_OVERLAY:-}" ]]; then
    source "$DRIVEGUARD_TENSORRT_OVERLAY/setup.bash"
    export LD_LIBRARY_PATH="$DRIVEGUARD_TENSORRT_OVERLAY/autoware_tensorrt_common/lib:${LD_LIBRARY_PATH:-}"
    export DRIVEGUARD_TRT_CACHE_FIRST=1
    echo "EXPERIMENTAL TENSORRT PREFIX: $DRIVEGUARD_TENSORRT_OVERLAY"
fi
if [[ -n "${DRIVEGUARD_POINTCLOUD_OVERLAY:-}" ]]; then
    test -f "$DRIVEGUARD_POINTCLOUD_OVERLAY/setup.bash"
    source "$DRIVEGUARD_POINTCLOUD_OVERLAY/setup.bash"
    echo "EXPERIMENTAL POINTCLOUD PREFIX: $(ros2 pkg prefix autoware_pointcloud_preprocessor)"
fi
# Per-session simulator-only launch shares; original install/source remains untouched.
test -f "$session/sensor-overlay.json"
test -f "$session/sensor-overlay/share/ament_index/resource_index/packages/common_sensor_launch"
test -f "$session/sensor-overlay/share/ament_index/resource_index/packages/awsim_sensor_kit_launch"
export AMENT_PREFIX_PATH="$session/sensor-overlay:${AMENT_PREFIX_PATH:-}"
map="$HOME/autoware_map/Shinjuku-Map/map"
model="$HOME/autoware_data/ml_models/lidar_centerpoint/centerpoint_tiny_ml_package.param.yaml"
test -f "$map/lanelet2_map.osm" || { echo 'Shinjuku map missing'; exit 1; }
test -f "$model" || { echo 'Pinned CenterPoint model missing'; exit 1; }
if pgrep -f '[r]os2 launch autoware_launch e2e_simulator.launch.xml' >/dev/null; then
    echo 'Autoware is already running'; exit 1
fi
nvidia-smi -L
python3 "$session/probe.py" --seconds 45 --output "$session/autoware-readiness.json"
validate_bridge
extra_launch_args=()
if [[ "${DRIVEGUARD_DISABLE_TRAFFIC_LIGHT_RECOGNITION:-}" == "1" ]]; then
    extra_launch_args+=(use_traffic_light_recognition:=false)
fi
if [[ "${DRIVEGUARD_EMPTY_ROAD_PERCEPTION:-}" == "1" ]]; then
    extra_launch_args+=(use_empty_dynamic_object_publisher:=true)
    echo 'EMPTY-ROAD PERCEPTION: heavy object recognition disabled; publishing empty objects'
fi
exec ros2 launch autoware_launch e2e_simulator.launch.xml \
    vehicle_model:=sample_vehicle sensor_model:=awsim_sensor_kit \
    map_path:="$map" launch_vehicle_interface:=true use_sim_time:=true rviz:=false \
    "${extra_launch_args[@]}" "$@"
