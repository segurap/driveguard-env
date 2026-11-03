#!/usr/bin/env bash
# Build the pinned row_step fix separately; never overwrite the installed package.
set -eo pipefail
session="${1:?Fresh absolute build directory required}"
patch_file="${2:?Patch path required}"
case "$session" in /tmp/driveguard-pointcloud-build-*) ;; *) echo 'Unexpected session directory'; exit 1;; esac
test ! -e "$session" || { echo 'Refusing to overwrite a build session'; exit 1; }
if pgrep -f '[r]os2 launch autoware_launch|^python3 -u /tmp/driveguard-bridge-' >/dev/null; then
  echo 'Stop the active Autoware/bridge session before building'; exit 1
fi
source_root=/home/dev/autoware/src/universe/autoware_universe
package=sensing/autoware_pointcloud_preprocessor
relative=src/outlier_filter/ring_outlier_filter_node.cpp
test "$(git hash-object "$source_root/$package/$relative")" = bcea63c4b353b2d064eccc6dfb54820be8636a20 || {
  echo 'Source differs from inspected blob; review before building'; exit 1;
}
mkdir -p "$session/src/sensing"
cp -a "$source_root/$package" "$session/src/sensing/"
git -C "$session/src" apply --check "$patch_file"
git -C "$session/src" apply "$patch_file"
echo "POINTCLOUD BUILD: source copied and patch applied only in $session"
source /opt/ros/humble/setup.bash
source /home/dev/autoware/install/setup.bash
export PATH="/usr/local/cuda/bin:$PATH"
export LD_LIBRARY_PATH="/usr/local/cuda/lib64:/opt/acados/lib:${LD_LIBRARY_PATH:-}"
export CMAKE_PREFIX_PATH="/opt/acados:${CMAKE_PREFIX_PATH:-}"
export ACADOS_SOURCE_DIR=/opt/acados
export MAKEFLAGS=-j1
export CMAKE_BUILD_PARALLEL_LEVEL=1
cd "$session"
colcon build --base-paths src --build-base build --install-base install \
  --packages-select autoware_pointcloud_preprocessor --executor sequential \
  --event-handlers console_direct+ --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
echo "POINTCLOUD BUILD COMPLETE: $session/install"
echo 'Overlay is built only; it has NOT been activated in simulator launches.'
