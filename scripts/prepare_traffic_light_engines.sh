#!/usr/bin/env bash
# Run from WSL. Prepare the same batch-6 CNNs sequentially, without simulation.
set -euo pipefail
docker exec driveguard-dev bash -c '
set -eo pipefail
if pgrep -f "[r]os2 launch autoware_launch|^python3 -u /tmp/driveguard-bridge-|[t]raffic_light_classifier_node"; then
  echo "Refusing model preparation while a diagnostic stack/bridge or classifier is active" >&2
  exit 1
fi
source /opt/ros/humble/setup.bash
source /home/dev/autoware/install/setup.bash
export ROS_DOMAIN_ID=44 ROS_LOCALHOST_ONLY=1 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
unset CYCLONEDDS_URI
models=/home/dev/autoware_data/ml_models
for kind in car pedestrian; do
  printf "\nMODEL PREPARATION: %s, build_only=true, maximum 900 seconds\n" "$kind"
  timeout --signal=INT --kill-after=15s 900s ros2 launch autoware_traffic_light_classifier \
    "${kind}_traffic_light_classifier.launch.xml" data_path:="$models" build_only:=true
done
printf "\nCACHE FILES (existence does not prove successful runtime inference)\n"
find "$models/traffic_light_classifier" -maxdepth 1 -type f -name "*.engine" -exec sha256sum {} \;
'
