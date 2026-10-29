#!/usr/bin/env bash
# Runpod may mount NVIDIA compute/GL libraries without the Xorg display module.
# Extract only the matching user-space Xorg files; never install kernel modules.
set -euo pipefail

XORG_DRIVER=/usr/lib/xorg/modules/drivers/nvidia_drv.so
XORG_EXTENSIONS=/usr/lib/xorg/modules/extensions
DRIVER_VERSION="$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -n1 | tr -d ' ')"
[[ "$DRIVER_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || {
  echo "Cannot determine a valid NVIDIA driver version: $DRIVER_VERSION" >&2
  exit 1
}
if [ -f "$XORG_DRIVER" ] &&
   [ -f "$XORG_EXTENSIONS/libglxserver_nvidia.so.$DRIVER_VERSION" ]; then
  exit 0
fi

WORKDIR="$(mktemp -d)"
trap 'rm -rf -- "$WORKDIR"' EXIT
DRIVER_RUN="NVIDIA-Linux-x86_64-${DRIVER_VERSION}-no-compat32.run"
DRIVER_URL="https://download.nvidia.com/XFree86/Linux-x86_64/${DRIVER_VERSION}/${DRIVER_RUN}"
echo "Installing NVIDIA Xorg display files for host driver ${DRIVER_VERSION}..."
curl --fail --location --silent --show-error --retry 2 "$DRIVER_URL" -o "$WORKDIR/$DRIVER_RUN"
sh "$WORKDIR/$DRIVER_RUN" --extract-only --target "$WORKDIR/extracted" >/dev/null
test -s "$WORKDIR/extracted/nvidia_drv.so"
test -s "$WORKDIR/extracted/libglxserver_nvidia.so.$DRIVER_VERSION"
sudo -n install -m 0644 "$WORKDIR/extracted/nvidia_drv.so" "$XORG_DRIVER"
sudo -n install -m 0644 "$WORKDIR/extracted/libglxserver_nvidia.so.$DRIVER_VERSION" \
  "$XORG_EXTENSIONS/libglxserver_nvidia.so.$DRIVER_VERSION"
sudo -n ln -sfn "libglxserver_nvidia.so.$DRIVER_VERSION" \
  "$XORG_EXTENSIONS/libglxserver_nvidia.so"
