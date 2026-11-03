#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
set -x
bash host/host-up.sh
bash host/diagnose-wsl-graphics.sh
if bash host/probe-mesa-dozen.sh; then
    echo 'Default Dozen probe returned zero. Review hardware device output before launching AWSIM.'
else
    echo 'Default Dozen probe failed; repeating the legacy creation-path comparison.'
    bash host/probe-mesa-dozen.sh --legacy || echo 'Legacy Dozen probe also failed; see saved logs.'
fi
set +x
echo 'Retest complete. Keep this WSL terminal open while reviewing results.'
exec bash
