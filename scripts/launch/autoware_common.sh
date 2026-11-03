# Shared by autoware_LTerm1 / autoware_LTerm2 (sourced, not run).
# Sets the same environment ~/.bashrc does, then checks the host-side prerequisites.

export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file://$HOME/cyclonedds.xml
# Keep OpenMP and BLAS thread pools bounded on GPU Pods. Their visible CPU
# count can greatly exceed the cgroup CPU quota, exhausting the task limit
# when AWSIM, TensorRT, and Autoware run together.
export OMP_NUM_THREADS=4
export OMP_THREAD_LIMIT=8
export OMP_DYNAMIC=FALSE
export OMP_MAX_ACTIVE_LEVELS=1
export OPENBLAS_NUM_THREADS=4
export MKL_NUM_THREADS=4
export NUMEXPR_NUM_THREADS=4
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
    # RunPod containers may hide host networking controls: the loopback
    # MULTICAST flag cannot be enabled from inside the pod (CAP_NET_ADMIN is
    # unavailable). Keep this strict on normal hosts, but allow the pod case.
    if ip link show lo | grep -q MULTICAST; then
        ok "lo multicast on"
    elif [ ! -e /proc/sys/net/core/rmem_max ]; then
        printf '  \e[33mWARN\e[0m  lo multicast unavailable in this container\n'
    else
        fail "lo multicast off"
    fi
    if [ ! -r /proc/sys/net/core/rmem_max ]; then
        # Some container runtimes (including Runpod's Pod runtime) hide this
        # host-level sysctl from the container. Continue with the kernel's
        # socket-buffer defaults; DDS can still validate them at startup.
        printf '  \e[33mWARN\e[0m  rmem_max unavailable in this container; using kernel defaults\n'
    elif [ "$(cat /proc/sys/net/core/rmem_max)" = 2147483647 ]; then
        ok "rmem_max set"
    else
        fail "rmem_max not set"
    fi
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
