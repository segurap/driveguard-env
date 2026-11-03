#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
mkdir -p artifacts/phase1
log="artifacts/phase1/wsl-container-graphics-$(date -u +%Y%m%dT%H%M%SZ).log"
exec > >(tee "$log") 2>&1
set -x
docker build --progress plain -f host/Dockerfile.graphics-probe -t driveguard-graphics-probe .
docker run --rm --gpus all --runtime=nvidia --device=/dev/dxg \
    -v /usr/lib/wsl:/usr/lib/wsl:ro -v /mnt/wslg:/mnt/wslg \
    -v /tmp/.X11-unix:/tmp/.X11-unix \
    -e DISPLAY=:0 -e XDG_RUNTIME_DIR=/mnt/wslg/runtime-dir \
    -e LD_LIBRARY_PATH=/usr/lib/wsl/lib -e GALLIUM_DRIVER=d3d12 \
    -e MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA \
    driveguard-graphics-probe bash -lc 'glxinfo -B; vulkaninfo --summary'
set +x
echo "Probe evidence: $log"
