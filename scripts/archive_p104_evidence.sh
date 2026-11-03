#!/usr/bin/env bash
# Archive the exact inputs for the reviewed P1-04 run and isolated GPU checks.
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
session=/tmp/driveguard-bridge-20261101T233907283677Z
destination="$repo/artifacts/phase1/autoware-bridge-20261101T233907283677Z"
docker exec driveguard-dev tar czf "$session/used-inputs.tgz" -C "$session" \
  windows.xml tcp.xml udp.xml routes.json bridge.py probe.py autoware.sh supervisor.py \
  prepare_overlay.py timestamp_trace.py camera_publish_worker.py background_sampler.py \
  process_exit_observer.py process_memory.py p104_interface_probe.py
docker cp "driveguard-dev:$session/used-inputs.tgz" "$destination/used-inputs.tgz"
target="$destination/tensorrt-qualification"
mkdir -p "$target"
qualification=/tmp/driveguard-trt-qualification-20261101T225907Z
for file in qualification.json car-0.log car-1.log pedestrian-0.log pedestrian-1.log fallback-missing.log fallback-truncated.log; do
  docker cp "driveguard-dev:$qualification/$file" "$target/$file"
done
docker cp driveguard-dev:/tmp/qualify_tensorrt_cache.py "$target/qualify_tensorrt_cache.py"
docker cp driveguard-dev:/tmp/check_trt_profile_mismatch.cpp "$target/check_trt_profile_mismatch.cpp"
docker cp driveguard-dev:/tmp/driveguard-dds-20261101T235229790385Z/probe.py \
  "$repo/artifacts/phase1/windows-wsl-dds-20261101T235229790385Z/probe.py"
echo 'P1-04 runtime inputs and isolated qualification evidence exported'
