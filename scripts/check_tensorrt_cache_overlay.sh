#!/usr/bin/env bash
# WSL: bounded classifier startup comparison; no images or full-stack launch.
set -euo pipefail
overlay="${1:?Explicit isolated install prefix required}"
case "$overlay" in /tmp/driveguard-tensorrt-build-*/install) ;; *) exit 1;; esac
repo="$(cd "$(dirname "$0")/.." && pwd)"
docker cp "$repo/scripts/time_owned_command.py" "driveguard-dev:$(dirname "$overlay")/time_owned_command.py"
docker exec -i driveguard-dev bash -s -- "$overlay" <<'CHECK'
set -eo pipefail
overlay="$1"
if pgrep -f '[r]os2 launch autoware_launch|^python3 -u /tmp/driveguard-bridge-|[t]raffic_light_classifier_node' >/dev/null; then
  echo 'Runtime/classifier already active'; exit 1
fi
source /opt/ros/humble/setup.bash
source /home/dev/autoware/install/setup.bash
source "$overlay/setup.bash"
export LD_LIBRARY_PATH="$overlay/autoware_tensorrt_common/lib:${LD_LIBRARY_PATH:-}"
export ROS_DOMAIN_ID=44 ROS_LOCALHOST_ONLY=1 RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
unset CYCLONEDDS_URI
session="/tmp/driveguard-tensorrt-check-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir "$session"
echo "TENSORRT CHECK EVIDENCE: $session"
binary="$(ros2 pkg prefix autoware_traffic_light_classifier)/lib/autoware_traffic_light_classifier/traffic_light_classifier_node"
sha256sum "$overlay/autoware_tensorrt_common/lib/libautoware_tensorrt_common.so"
# The ROS executable can dlopen its component, so ldd need not list this dependency.
# The opt-in implementation marker is required below to prove the changed path ran.
ldd "$binary" | grep autoware_tensorrt_common || true
models=/home/dev/autoware_data/ml_models
sha256sum "$models"/traffic_light_classifier/*.engine > "$session/engines-before.sha256"
for mode in 0 1; do
  export DRIVEGUARD_TRT_CACHE_FIRST="$mode"
  for kind in car pedestrian; do
    echo "TENSORRT CHECK: mode=$mode kind=$kind (120-second limit)"
    python3 "$(dirname "$overlay")/time_owned_command.py" --seconds 120 --output "$session/$mode-$kind.time.json" -- \
      ros2 launch autoware_traffic_light_classifier \
      "${kind}_traffic_light_classifier.launch.xml" data_path:="$models" build_only:=true \
      2>&1 | tee "$session/$mode-$kind.log"
    grep -q 'process has finished cleanly' "$session/$mode-$kind.log"
    if test "$mode" = 1; then
      grep -q 'DriveGuard: cached engine validated without builder' "$session/$mode-$kind.log"
      if grep -q -e 'Init builder kernel library' -e 'Starting to build engine' "$session/$mode-$kind.log"; then
        echo 'Unexpected builder work in opt-in case'; exit 1
      fi
    else
      grep -q 'Init builder kernel library' "$session/$mode-$kind.log"
    fi
    cat "$session/$mode-$kind.time.json"
  done
done
sha256sum -c "$session/engines-before.sha256"
echo 'TENSORRT CLASSIFIER STARTUP CHECK PASSED; inference and rebuild fallback are not yet qualified'
CHECK
