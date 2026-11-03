#!/usr/bin/env bash
# Run on the HOST (desktop terminal) after every login/reboot, from the driveguard-env folder:
#   bash host/host-up.sh
# Checks each host-side prerequisite and only fixes what is missing. Safe to re-run.
CONTAINER=driveguard-dev
cd "$(dirname "$(readlink -f "$0")")/.."
SYSCTL_FILE=/etc/sysctl.d/10-cyclone-max.conf
ok()   { printf '  \e[32mOK\e[0m    %s\n' "$*"; }
fix()  { printf '  \e[33mFIX\e[0m   %s\n' "$*"; }
fail() { printf '  \e[31mFAIL\e[0m  %s\n' "$*"; FAILED=1; }
FAILED=0

echo "== Autoware host prerequisites =="

# 1. Loopback multicast (CycloneDDS uses lo) -- resets on every reboot
if ip link show lo | grep -q MULTICAST; then
    ok "lo multicast on"
else
    fix "enabling lo multicast (sudo)"
    sudo ip link set lo multicast on && ok "lo multicast on" || fail "could not enable lo multicast"
fi

# 2. CycloneDDS kernel buffers -- persisted in $SYSCTL_FILE, re-applied only if missing
if [ ! -f "$SYSCTL_FILE" ]; then
    fix "writing $SYSCTL_FILE (sudo)"
    printf 'net.core.rmem_max=2147483647\nnet.ipv4.ipfrag_time=3\nnet.ipv4.ipfrag_high_thresh=134217728\n' | sudo tee "$SYSCTL_FILE" >/dev/null
fi
if [ "$(sysctl -n net.core.rmem_max)" = 2147483647 ] && [ "$(sysctl -n net.ipv4.ipfrag_time)" = 3 ]; then
    ok "sysctl buffers set"
else
    fix "applying $SYSCTL_FILE (sudo)"
    sudo sysctl -q -p "$SYSCTL_FILE" && ok "sysctl buffers set" || fail "sysctl apply failed"
fi

# 3. Let the container open windows on this X display (AWSIM, RViz)
if [ -z "$DISPLAY" ]; then
    fail "DISPLAY not set -- run this from a terminal on the desktop, not a TTY/ssh"
elif xhost | grep -q '^LOCAL:'; then
    ok "xhost allows local containers ($DISPLAY)"
else
    fix "xhost +local:"
    xhost +local: >/dev/null && ok "xhost allows local containers ($DISPLAY)" || fail "xhost failed"
fi

# 4. Container running
DOCKER=docker
docker info >/dev/null 2>&1 || DOCKER="sudo docker"
state=$($DOCKER inspect -f '{{.State.Status}}' "$CONTAINER" 2>/dev/null)
if [ "$state" = running ]; then
    ok "container $CONTAINER running"
elif [ -n "$state" ]; then
    fix "starting container $CONTAINER (was $state)"
    $DOCKER compose up -d driveguard >/dev/null && ok "container $CONTAINER running" || fail "could not start $CONTAINER"
else
    fix "creating container $CONTAINER"; $DOCKER compose up -d driveguard >/dev/null && ok "container $CONTAINER running" || fail "could not create $CONTAINER (run host/build.sh first)"
fi

# 5. GPU visible inside the container (host systemctl reloads can revoke it, see README, Troubleshooting)
if [ "$($DOCKER inspect -f '{{.State.Status}}' "$CONTAINER" 2>/dev/null)" = running ]; then
    if $DOCKER exec "$CONTAINER" nvidia-smi -L >/dev/null 2>&1; then
        ok "GPU visible in container"
    else
        echo
        echo "  GPU is NOT visible inside $CONTAINER (NVML error). Fix = restart the container."
        echo "  This closes every shell inside it (Claude, AWSIM, Autoware). Files are kept."
        read -r -p "  Restart $CONTAINER now? [y/N] " ans
        if [ "$ans" = y ] || [ "$ans" = Y ]; then
            $DOCKER restart "$CONTAINER" >/dev/null
            if $DOCKER exec "$CONTAINER" nvidia-smi -L >/dev/null 2>&1; then ok "GPU visible in container"
            else fail "GPU still missing after restart -- check host: nvidia-smi"; fi
        else
            fail "GPU missing in container (restart skipped)"
        fi
    fi
fi

echo
if [ "$FAILED" = 0 ]; then
    echo "All good. Open a container shell:  docker exec -it $CONTAINER bash"
    echo "  terminal 1: autoware_LTerm1   (AWSIM)"
    echo "  terminal 2: autoware_LTerm2   (Autoware)"
else
    echo "Some checks failed -- see FAIL lines above."
    exit 1
fi
