#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
mkdir -p artifacts/phase1
image=driveguard-dozen-probe
dockerfile=host/Dockerfile.dozen-probe
if [ "${1:-}" = --legacy ]; then
    image=driveguard-dozen-legacy-probe
    dockerfile=host/Dockerfile.dozen-legacy-probe
fi
log="artifacts/phase1/$image-$(date -u +%Y%m%dT%H%M%SZ).log"
exec > >(tee "$log") 2>&1
set -x
docker build --progress plain --build-context mesa_source=artifacts/graphics-source \
    -f "$dockerfile" -t "$image" .
set +e
docker run --rm --gpus all --runtime=nvidia --device=/dev/dxg \
    -v /usr/lib/wsl:/usr/lib/wsl:ro -v /mnt/wslg:/mnt/wslg \
    -v /tmp/.X11-unix:/tmp/.X11-unix \
    -e DISPLAY=:0 -e XDG_RUNTIME_DIR=/mnt/wslg/runtime-dir \
    -e LD_LIBRARY_PATH=/opt/mesa-dozen/lib:/usr/lib/wsl/lib \
    -e VK_ICD_FILENAMES=/opt/mesa-dozen/share/vulkan/icd.d/dzn_icd.x86_64.json \
    -e MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA \
    "$image" timeout 40 vulkaninfo --summary
result=$?
printf '%s\n' "$result" > "$log.exit"
set +x
echo "Dozen probe exit $result. Inspect actual physical device and errors in $log."
exit "$result"
