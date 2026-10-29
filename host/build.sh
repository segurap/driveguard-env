#!/usr/bin/env bash
# Run once on the HOST, from the driveguard-env folder:  bash host/build.sh
# Checks the host prerequisites, then builds the image (about 2 hours) and starts the container.
# Re-run after a pin bump; Docker reuses every stage that didn't change.
set -eo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."

fail() { printf '\e[31mFAIL\e[0m  %s\n' "$*"; exit 1; }
ok()   { printf '\e[32mOK\e[0m    %s\n' "$*"; }

echo "== Host prerequisites =="
grep -q 'VERSION_ID="22.04"\|VERSION_ID="24.04"' /etc/os-release || echo "WARN  untested host OS; Ubuntu 22.04/24.04 expected"
nvidia-smi -L >/dev/null 2>&1 && ok "NVIDIA driver: $(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader | head -1)" \
    || fail "nvidia-smi not working: install the NVIDIA driver first (README step 1)"
command -v docker >/dev/null || fail "docker not installed (README step 2)"
DOCKER=docker; docker info >/dev/null 2>&1 || DOCKER="sudo docker"
$DOCKER compose version >/dev/null 2>&1 || fail "docker compose plugin missing (README step 2)"
$DOCKER info 2>/dev/null | grep -q 'nvidia' || fail "NVIDIA runtime not configured for Docker (README step 3)"
ok "docker + compose + NVIDIA runtime"
free_gb=$(df -BG --output=avail "$($DOCKER info -f '{{.DockerRootDir}}' 2>/dev/null || echo /var/lib/docker)" 2>/dev/null | tail -1 | tr -dc 0-9)
[ -n "$free_gb" ] && [ "$free_gb" -lt 60 ] && echo "WARN  only ${free_gb} GB free for Docker; about 60 GB recommended"

# Build the container user with your UID/GID so files in ./src stay yours
printf 'HOST_UID=%s\nHOST_GID=%s\n' "$(id -u)" "$(id -g)" > .env
ok "wrote .env (UID $(id -u), GID $(id -g))"

echo
echo "== Building driveguard-dev image (first build about 2 hours) =="
$DOCKER compose --profile standard build driveguard
$DOCKER compose --profile standard up -d driveguard
echo
echo "Done. Next: bash host/host-up.sh   then   docker exec -it driveguard-dev bash"
