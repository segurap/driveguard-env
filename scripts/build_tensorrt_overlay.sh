#!/usr/bin/env bash
# WSL entry point: isolated build, original install/source untouched.
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
session="/tmp/driveguard-tensorrt-build-$(date -u +%Y%m%dT%H%M%SZ)"
docker exec driveguard-dev mkdir "$session"
docker cp "$repo/patches/universe/autoware_universe/0002-tensorrt-cache-first.patch" "driveguard-dev:$session/fix.patch"
docker exec -i driveguard-dev bash -s -- "$session" <<'BUILD'
set -eo pipefail
session="$1"
if pgrep -f '[r]os2 launch autoware_launch|^python3 -u /tmp/driveguard-bridge-|[t]raffic_light_classifier_node' >/dev/null; then
  echo 'Stop active runtime/classifier processes before building'; exit 1
fi
source_root=/home/dev/autoware/src/universe/autoware_universe
package=perception/autoware_tensorrt_common
test "$(git hash-object "$source_root/$package/src/tensorrt_common.cpp")" = c5c643e3c454ee79646a27f59f5d76fbac1e7471 || {
  echo 'Source differs from inspected blob'; exit 1;
}
mkdir -p "$session/src/perception"
cp -a "$source_root/$package" "$session/src/perception/"
git -C "$session/src" apply --check "$session/fix.patch"
git -C "$session/src" apply "$session/fix.patch"
source /opt/ros/humble/setup.bash
source /home/dev/autoware/install/setup.bash
export PATH="/usr/local/cuda/bin:$PATH"
export LD_LIBRARY_PATH="/usr/local/cuda/lib64:/opt/acados/lib:${LD_LIBRARY_PATH:-}"
export CMAKE_BUILD_PARALLEL_LEVEL=1 MAKEFLAGS=-j1
cd "$session"
echo "TENSORRT OVERLAY BUILD: $session"
colcon build --base-paths src --build-base build --install-base install \
  --packages-select autoware_tensorrt_common --executor sequential \
  --event-handlers console_direct+ --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
find "$session/install" -type f -name '*.so*' -exec sha256sum {} \;
echo "TENSORRT OVERLAY BUILT (not activated): $session/install"
BUILD
