#!/usr/bin/env bash
set -euo pipefail

ENABLE_VNC="${ENABLE_VNC:-0}"
ENABLE_VIRTUALGL="${ENABLE_VIRTUALGL:-1}"
VNC_PORT="${VNC_PORT:-5901}"
DISPLAY_NUM="${DISPLAY_NUM:-1}"
DISPLAY=":${DISPLAY_NUM}"
GEOMETRY="${VNC_GEOMETRY:-1920x1080}"
DEPTH="${VNC_DEPTH:-24}"
VNC_SECURITY_TYPES="${VNC_SECURITY_TYPES:-}"
VNC_PASSWORD="${VNC_PASSWORD:-}"

# Default command if none provided
CMD=("$@")
if [ ${#CMD[@]} -eq 0 ]; then
  CMD=("sleep" "infinity")
fi

if [ "$ENABLE_VNC" != "1" ]; then
  exec "${CMD[@]}"
fi

# Must have TurboVNC + VirtualGL installed
command -v vncserver >/dev/null
if [ "$ENABLE_VIRTUALGL" = "1" ]; then
  command -v vglrun >/dev/null
fi

# Create runtime dirs
mkdir -p /tmp/.X11-unix
chmod 1777 /tmp/.X11-unix

# Start a lightweight WM inside the session via xstartup
VNC_HOME="/home/dev"
install -d -m 700 "${VNC_HOME}/.vnc"
cat > "${VNC_HOME}/.vnc/xstartup" <<'EOF'
#!/bin/sh
unset SESSION_MANAGER
unset DBUS_SESSION_BUS_ADDRESS
openbox-session &
EOF
chown -R dev:dev "${VNC_HOME}/.vnc"
chmod +x "${VNC_HOME}/.vnc/xstartup"

if [ -z "$VNC_SECURITY_TYPES" ]; then
  if [ -z "$VNC_PASSWORD" ]; then
    echo "VNC_PASSWORD is required unless VNC_SECURITY_TYPES is explicitly set." >&2
    exit 1
  fi
  umask 077
  printf '%s\n' "$VNC_PASSWORD" | vncpasswd -f > "${VNC_HOME}/.vnc/passwd"
  unset VNC_PASSWORD
fi

# Start TurboVNC (runs its own X server)
# -nolisten tcp is fine; you connect via the VNC server port mapping
VNC_ARGS=(
  "${DISPLAY}"
  -geometry "${GEOMETRY}"
  -depth "${DEPTH}"
  -rfbport "${VNC_PORT}"
  -localhost no
)
if [ -n "$VNC_SECURITY_TYPES" ]; then
  VNC_ARGS+=(-securitytypes "$VNC_SECURITY_TYPES")
fi
vncserver "${VNC_ARGS[@]}"

# Run the user command under VirtualGL so OpenGL uses the NVIDIA GPU
# Example: vglrun rviz2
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
if [ "$ENABLE_VIRTUALGL" = "1" ]; then
  exec vglrun "${RUN_CMD[@]}"
fi
exec "${RUN_CMD[@]}"
