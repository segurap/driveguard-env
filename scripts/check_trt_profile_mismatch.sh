#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
docker cp "$repo/scripts/check_trt_profile_mismatch.cpp" driveguard-dev:/tmp/check_trt_profile_mismatch.cpp
docker exec driveguard-dev bash -c '
set -e
if pgrep -f "[t]raffic_light_classifier_node|[r]os2 launch autoware_launch"; then exit 1; fi
prefix=/tmp/driveguard-tensorrt-build-20261101T222235Z/install/autoware_tensorrt_common
session="/tmp/driveguard-trt-profile-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir "$session"
echo "PROFILE TEST EVIDENCE: $session"
cp /home/dev/autoware_data/ml_models/traffic_light_classifier/traffic_light_classifier_mobilenetv2_batch_6.onnx "$session/model.onnx"
cp /home/dev/autoware_data/ml_models/traffic_light_classifier/traffic_light_classifier_mobilenetv2_batch_6.engine "$session/model.engine"
export LD_LIBRARY_PATH="$prefix/lib:/usr/local/cuda/lib64:${LD_LIBRARY_PATH:-}"
g++ -std=c++17 /tmp/check_trt_profile_mismatch.cpp -o "$session/check" \
  -I"$prefix/include/autoware_tensorrt_common" -I/usr/local/cuda/include \
  -L"$prefix/lib" -L/usr/local/cuda/lib64 -lautoware_tensorrt_common -lnvinfer -lcudart
DRIVEGUARD_TRT_CACHE_FIRST=1 timeout --signal=INT --kill-after=15s 240s "$session/check" "$session/model.onnx" "$session/model.engine"
'
