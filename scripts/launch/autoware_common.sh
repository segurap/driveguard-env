# Shared by autoware_LTerm1 / autoware_LTerm2 (sourced, not run).
# Sets the same environment ~/.bashrc does, then checks the host-side prerequisites.

export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file://$HOME/cyclonedds.xml
export LD_LIBRARY_PATH="/usr/local/cuda/lib64:${LD_LIBRARY_PATH}"
export LD_LIBRARY_PATH="/opt/acados/lib:${LD_LIBRARY_PATH}"
source /opt/ros/humble/setup.bash
for _x in /tmp/.X11-unix/X*; do [ -S "$_x" ] && export DISPLAY=":${_x##*X}" && break; done; unset _x

ok()   { printf '  \e[32mOK\e[0m    %s\n' "$*"; }
fail() { printf '  \e[31mFAIL\e[0m  %s\n' "$*"; PREFLIGHT_FAILED=1; }

preflight() {
    PREFLIGHT_FAILED=0
    echo "== Preflight =="
    nvidia-smi -L >/dev/null 2>&1 && ok "GPU visible" || fail "GPU not visible (NVML error)"
    ip link show lo | grep -q MULTICAST && ok "lo multicast on" || fail "lo multicast off"
    [ "$(cat /proc/sys/net/core/rmem_max)" = 2147483647 ] && ok "rmem_max set" || fail "rmem_max not set"
    if [ -z "$DISPLAY" ]; then
        fail "no X display shared into the container"
    elif xdpyinfo >/dev/null 2>&1; then
        ok "X display $DISPLAY reachable"
    else
        fail "X display $DISPLAY refused (xhost +local: not run)"
    fi
    if [ "$PREFLIGHT_FAILED" != 0 ]; then
        echo
        echo "Fix on the HOST (desktop terminal), in the driveguard-env folder:  bash host/host-up.sh"
        exit 1
    fi
}
