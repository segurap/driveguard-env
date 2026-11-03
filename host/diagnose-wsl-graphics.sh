#!/usr/bin/env bash
# Host-side graphics probes. Installs only diagnostic tools when explicitly requested.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
mkdir -p artifacts/phase1
log="artifacts/phase1/wsl-graphics-$(date -u +%Y%m%dT%H%M%SZ).log"
exec > >(tee "$log") 2>&1
probe() { printf '\nCOMMAND:'; printf ' %q' "$@"; printf '\n'; "$@"; printf 'EXIT: %s\n' "$?"; }
if [ "${1:-}" = --install-tools ]; then
    [ "$(id -u)" = 0 ] || { echo 'Tool installation requires root.'; exit 1; }
    probe apt-get update
    probe apt-get install -y --no-install-recommends vulkan-tools mesa-utils
fi
probe uname -a
probe nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
probe ls -l /dev/dxg /usr/lib/wsl/lib/libd3d12.so /usr/lib/wsl/lib/libdxcore.so
probe cat /mnt/wslg/versions.txt
probe ls /usr/share/vulkan/icd.d
probe printenv DISPLAY WAYLAND_DISPLAY XDG_RUNTIME_DIR
export DISPLAY="${DISPLAY:-:0}"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/mnt/wslg/runtime-dir}"
probe timeout 20 glxinfo -B
probe env GALLIUM_DRIVER=d3d12 MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA timeout 20 glxinfo -B
probe timeout 20 vulkaninfo --summary
probe docker inspect driveguard-dev --format '{{json .HostConfig.Devices}} {{json .Mounts}}'
probe docker exec driveguard-dev ls -l /dev/dxg /usr/lib/wsl/lib/libd3d12.so /usr/lib/wsl/lib/libdxcore.so
probe docker exec driveguard-dev ls /usr/share/vulkan/icd.d
echo "Diagnostic log: $log"
