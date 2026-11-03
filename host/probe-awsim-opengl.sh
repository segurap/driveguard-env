#!/usr/bin/env bash
# Bounded rendering experiment; never replaces the reference container or binary.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
evidence="$PWD/artifacts/phase1/awsim-opengl-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$evidence"
exec > >(tee "$evidence/terminal.log") 2>&1
if docker exec driveguard-dev pgrep -f '^./AWSIM-Demo-Lightweight[.]x86_64$' >/dev/null; then
    echo 'Original AWSIM is active. Stop it before running a second simulator.'; exit 1
fi
set -x
# The expected timeout exit 124 means the bounded experiment ended; it is not a pass.
set +e
docker run --rm --name driveguard-awsim-glprobe --gpus all --runtime=nvidia --device=/dev/dxg \
    --network host --ipc host \
    -v /usr/lib/wsl:/usr/lib/wsl:ro -v /mnt/wslg:/mnt/wslg \
    -v /tmp/.X11-unix:/tmp/.X11-unix -v "$evidence:/evidence" \
    -e DISPLAY=:0 -e XDG_RUNTIME_DIR=/mnt/wslg/runtime-dir \
    -e LD_LIBRARY_PATH=/usr/lib/wsl/lib -e GALLIUM_DRIVER=d3d12 \
    -e MESA_D3D12_DEFAULT_ADAPTER_NAME=NVIDIA -e __GLX_VENDOR_LIBRARY_NAME=mesa \
    driveguard-graphics-probe bash -lc \
    'source "$HOME/.local/bin/autoware_common.sh"; cd "$HOME/awsim/AWSIM-Demo-Lightweight"; timeout --signal=INT --kill-after=10 60 ./AWSIM-Demo-Lightweight.x86_64 -force-glcore -logFile /evidence/Player.log'
result=$?
set -e
printf '%s\n' "$result" > "$evidence/probe.exit"
set +x
echo "Probe exit $result (124 is timeout, not success). Evidence: $evidence"
