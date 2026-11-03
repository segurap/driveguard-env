#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
mkdir -p artifacts/graphics-source
archive=artifacts/graphics-source/mesa-26.2.2.tar.xz
set -x
if [ ! -f "$archive" ]; then
    curl -fL --retry 3 https://archive.mesa3d.org/mesa-26.2.2.tar.xz -o "$archive.download"
    mv "$archive.download" "$archive"
fi
sha256sum "$archive"
tar -xOf "$archive" mesa-26.2.2/meson.build | grep -n -A8 -B5 -E 'directx|d3d12|dxcompiler|meson_version|with_dzn'
tar -xOf "$archive" mesa-26.2.2/meson.options | grep -n -A12 -B3 -E 'microsoft-experimental|vulkan-drivers|gallium-drivers'
