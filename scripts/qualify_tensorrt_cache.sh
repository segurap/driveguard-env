#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
session="/tmp/driveguard-trt-qualification-$(date -u +%Y%m%dT%H%M%SZ)"
echo "QUALIFICATION EVIDENCE: $session"
docker cp "$repo/scripts/qualify_tensorrt_cache.py" driveguard-dev:/tmp/qualify_tensorrt_cache.py
docker exec -e DRIVEGUARD_TRT_CACHE_FIRST=1 driveguard-dev bash -c '
set -e
if pgrep -f "[r]os2 launch autoware_launch|[t]raffic_light_classifier_node"; then exit 1; fi
source /opt/ros/humble/setup.bash
source /home/dev/autoware/install/setup.bash
source /tmp/driveguard-tensorrt-build-20261101T222235Z/install/setup.bash
export LD_LIBRARY_PATH="/tmp/driveguard-tensorrt-build-20261101T222235Z/install/autoware_tensorrt_common/lib:${LD_LIBRARY_PATH:-}"
export ROS_DOMAIN_ID=44 ROS_LOCALHOST_ONLY=1 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
unset CYCLONEDDS_URI
exec python3 -u /tmp/qualify_tensorrt_cache.py --directory "$1"
' bash "$session"
