#!/usr/bin/env bash
set -euo pipefail

ENABLE_VNC="${ENABLE_VNC:-0}"
ENABLE_HEADLESS_DISPLAY="${ENABLE_HEADLESS_DISPLAY:-0}"
ENABLE_VIRTUALGL="${ENABLE_VIRTUALGL:-0}"
VNC_PORT="${VNC_PORT:-5901}"
DISPLAY_NUM="${DISPLAY_NUM:-0}"
DISPLAY=":${DISPLAY_NUM}"
GEOMETRY="${VNC_GEOMETRY:-1920x1080}"
DEPTH="${VNC_DEPTH:-24}"
VNC_SECURITY_TYPES="${VNC_SECURITY_TYPES:-}"
VNC_PASSWORD="${VNC_PASSWORD:-}"
VNC_START_APPS="${VNC_START_APPS:-0}"
VNC_START_AWSIM="${VNC_START_AWSIM:-0}"
GEOMETRY_WIDTH="${GEOMETRY%x*}"
GEOMETRY_HEIGHT="${GEOMETRY#*x}"

# Default command if none provided
CMD=("$@")
if [ ${#CMD[@]} -eq 0 ]; then
  CMD=("sleep" "infinity")
fi

if [ "$ENABLE_VNC" != "1" ] && [ "$ENABLE_HEADLESS_DISPLAY" != "1" ]; then
  exec "${CMD[@]}"
fi

# VNC is attached to the NVIDIA-backed Xorg display. This avoids a second
# X server and keeps AWSIM (Vulkan) and RViz on the same visible desktop.
command -v Xorg >/dev/null
command -v xrandr >/dev/null
if [ "$ENABLE_VNC" = "1" ]; then
  command -v x11vnc >/dev/null
fi

# Create runtime dirs
mkdir -p /tmp/.X11-unix
chmod 1777 /tmp/.X11-unix 2>/dev/null || true

# Start a headless NVIDIA Xorg display when Runpod has not provided one.
VNC_HOME="/home/dev"
install -d -m 700 "${VNC_HOME}/.vnc"

if ! xdpyinfo -display "${DISPLAY}" >/dev/null 2>&1; then
  # Runpod exposes GPU compute libraries but may omit the Xorg driver module.
  # Install only display modules matching the assigned host driver version.
  /usr/local/bin/ensure_nvidia_xorg.sh
  GPU_BUS_ID="$(nvidia-smi --query-gpu=pci.bus_id --format=csv,noheader | head -n1 | tr -d ' ')"
  GPU_BUS_HEX="${GPU_BUS_ID#*:}"
  GPU_BUS_HEX="${GPU_BUS_HEX%%:*}"
  GPU_BUS_DEC=$((16#${GPU_BUS_HEX}))
  cat > "${VNC_HOME}/.vnc/xorg-nvidia.conf" <<EOF
Section "ServerLayout"
    Identifier "Layout0"
    Screen 0 "Screen0"
EndSection
Section "Module"
    Load "glx"
EndSection
Section "Device"
    Identifier "Device0"
    Driver "nvidia"
    BusID "PCI:${GPU_BUS_DEC}:0:0"
    Option "AllowEmptyInitialConfiguration" "True"
EndSection
Section "Screen"
    Identifier "Screen0"
    Device "Device0"
    DefaultDepth 24
    SubSection "Display"
        Depth 24
        Virtual ${GEOMETRY_WIDTH} ${GEOMETRY_HEIGHT}
    EndSubSection
EndSection
EOF
  start_xorg() {
    sudo -n Xorg "${DISPLAY}" -config "${VNC_HOME}/.vnc/xorg-nvidia.conf" \
      -noreset -nolisten tcp -novtswitch -sharevts -ac \
      -logfile "${VNC_HOME}/.vnc/Xorg${DISPLAY_NUM}.log" >/dev/null 2>&1 &
    XORG_PID=$!
  }
  wait_for_xorg() {
    for _ in $(seq 1 30); do
      xdpyinfo -display "${DISPLAY}" >/dev/null 2>&1 && return 0
      kill -0 "${XORG_PID}" 2>/dev/null || return 1
      sleep 1
    done
    return 1
  }

  start_xorg
  if ! wait_for_xorg && grep -q 'Failed to acquire modesetting permission' \
    "${VNC_HOME}/.vnc/Xorg${DISPLAY_NUM}.log"; then
    # Some Runpod hosts deny container access to /dev/dri. NVIDIA Xorg can
    # still provide a GPU-backed virtual display without scanout.
    sed -i '/Option "AllowEmptyInitialConfiguration" "True"/a\    Option "UseDisplayDevice" "None"' \
      "${VNC_HOME}/.vnc/xorg-nvidia.conf"
    start_xorg
    wait_for_xorg || true
  fi
fi
xdpyinfo -display "${DISPLAY}" >/dev/null 2>&1 || {
  echo "X display ${DISPLAY} did not become available" >&2
  exit 1
}

# Xorg's virtual framebuffer size alone does not select the output mode. A
# default 1024x768 mode leaves the desktop centered inside a 1920x1080 VNC view.
CONNECTED_OUTPUT="$(xrandr --display "${DISPLAY}" --query | awk '$2 == "connected" {print $1; exit}')"
if [ -n "${CONNECTED_OUTPUT}" ]; then
  xrandr --display "${DISPLAY}" --output "${CONNECTED_OUTPUT}" --mode "${GEOMETRY}" || \
    echo "Warning: could not set ${CONNECTED_OUTPUT} to ${GEOMETRY}" >&2
fi

VNC_PID=""
if [ "$ENABLE_VNC" = "1" ]; then
  # The desktop and VNC server are optional consumers of the same X display.
  sudo -n -u dev env DISPLAY="${DISPLAY}" dbus-launch --exit-with-session startxfce4 \
    >"${VNC_HOME}/.vnc/xfce.log" 2>&1 &

  if [ -z "$VNC_SECURITY_TYPES" ]; then
    if [ -z "$VNC_PASSWORD" ]; then
      echo "VNC_PASSWORD is required when VNC is enabled." >&2
      exit 1
    fi
    if [ "${#VNC_PASSWORD}" -gt 8 ]; then
      echo "VNC_PASSWORD must be eight characters or fewer with classic VNC authentication." >&2
      exit 1
    fi
    umask 077
    printf '%s\n' "$VNC_PASSWORD" | vncpasswd -f > "${VNC_HOME}/.vnc/passwd"
    unset VNC_PASSWORD
  else
    echo "VNC_SECURITY_TYPES is not supported by this x11vnc configuration; unset it and provide VNC_PASSWORD." >&2
    exit 1
  fi

  # Export the existing Xorg framebuffer over VNC.
  X11VNC_ARGS=(
    -display "${DISPLAY}"
    -rfbport "${VNC_PORT}"
    -forever -shared -noxdamage -noshm
    -rfbauth "${VNC_HOME}/.vnc/passwd"
  )
  x11vnc "${X11VNC_ARGS[@]}" >"${VNC_HOME}/.vnc/x11vnc.log" 2>&1 &
  VNC_PID=$!

  if [ "$VNC_START_APPS" = "1" ]; then
    echo "Starting RViz in the VNC desktop (AWSIM remains explicit because it must be started before Autoware)..."
    sudo -n -u dev env DISPLAY="${DISPLAY}" bash -lc \
      'source /opt/ros/humble/setup.bash; source /home/dev/autoware/install/setup.bash; exec rviz2' \
      >"${VNC_HOME}/.vnc/rviz.log" 2>&1 &
  fi
fi

if [ "$VNC_START_AWSIM" = "1" ]; then
  AWSIM_BIN="/home/dev/awsim/AWSIM-Demo-Lightweight/AWSIM-Demo-Lightweight.x86_64"
  if [ ! -x "$AWSIM_BIN" ]; then
    echo "VNC_START_AWSIM=1 but AWSIM is not installed: $AWSIM_BIN" >&2
    [ -z "$VNC_PID" ] || kill "$VNC_PID" 2>/dev/null || true
    exit 1
  fi
  echo "Starting AWSIM on the NVIDIA X display..."
  sudo -n -u dev env DISPLAY="${DISPLAY}" bash -lc \
    'cd /home/dev/awsim/AWSIM-Demo-Lightweight && exec env __NV_PRIME_RENDER_OFFLOAD=1 __VK_LAYER_NV_optimus=NVIDIA_only ./AWSIM-Demo-Lightweight.x86_64' \
    >"${VNC_HOME}/.vnc/awsim.log" 2>&1 &
fi

# Run the user command directly on the NVIDIA-backed display. VirtualGL is
# intentionally not used here; AWSIM uses Vulkan and both apps share DISPLAY.
export DISPLAY
RUN_CMD=(
  bash -c '
    source /opt/ros/humble/setup.bash
    [ -f /home/dev/autoware/install/setup.bash ] && source /home/dev/autoware/install/setup.bash
    [ -f /home/dev/driveguard_ws/install/setup.bash ] && source /home/dev/driveguard_ws/install/setup.bash
    export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
    export CYCLONEDDS_URI=file:///home/dev/cyclonedds.xml
    exec "$@"
  ' bash "${CMD[@]}"
)
export VGL_DISPLAY="${DISPLAY}"
"${RUN_CMD[@]}"
status=$?
[ -z "$VNC_PID" ] || kill "$VNC_PID" 2>/dev/null || true
exit "$status"
