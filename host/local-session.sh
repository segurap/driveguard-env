#!/usr/bin/env bash
# Visible WSL terminal entry point; keep one terminal per long-running program.
set -eo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
case "${1:-}" in
  prepare)
    set -x
    command -v xhost >/dev/null || { apt-get update && apt-get install -y x11-xserver-utils; }
    bash host/host-up.sh
    docker exec driveguard-dev nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv
    docker exec driveguard-dev bash -lc 'source "$HOME/.local/bin/autoware_common.sh"; preflight'
    set +x
    echo 'Preparation passed. Keep this WSL terminal open; launch AWSIM in another terminal.'
    exec bash
    ;;
  awsim)
    set -x
    exec docker exec -it driveguard-dev bash -ic 'autoware_LTerm1'
    ;;
  verify)
    set -x
    docker ps -a --format '{{.Names}} {{.Status}}'
    docker exec driveguard-dev bash -lc 'source "$HOME/.local/bin/autoware_common.sh"; preflight'
    ;;
  status)
    set -x
    docker exec driveguard-dev nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv
    docker exec driveguard-dev bash -lc 'pgrep -af "AWSIM|e2e_simulator" || true; tail -60 "$HOME/.config/unity3d/TIERIV/AWSIM/Player.log" 2>/dev/null || true'
    docker exec driveguard-dev bash -lc 'source /opt/ros/humble/setup.bash; source "$HOME/autoware/install/setup.bash"; timeout 20 ros2 topic list -t'
    ;;
  capture)
    set -x
    evidence="artifacts/phase1/runtime-$(date -u +%Y%m%dT%H%M%SZ)"
    container_evidence="/tmp/$(basename "$evidence")"
    mkdir -p "$evidence"
    docker cp driveguard-dev:/home/dev/.config/unity3d/TIERIV/AWSIM/Player.log "$evidence/Player.log"
    docker image inspect driveguard-dev:latest --format '{{.Id}}' > "$evidence/image-id.txt"
    docker cp scripts/collect_phase1.py driveguard-dev:/tmp/collect_phase1.py
    docker exec -e DRIVEGUARD_CAPTURE_DIR="$container_evidence" driveguard-dev bash -lc 'source /opt/ros/humble/setup.bash; source "$HOME/autoware/install/setup.bash"; python3 /tmp/collect_phase1.py runtime --output "$DRIVEGUARD_CAPTURE_DIR" --topic /sensing/lidar/top/pointcloud_raw --timeout 10'
    docker cp "driveguard-dev:$container_evidence" "$evidence/ros"
    echo "Saved runtime evidence: $evidence"
    ;;
  stop-failed-awsim)
    set -x
    # Match only the failed simulator launched by autoware_LTerm1, not arbitrary shells.
    docker exec driveguard-dev pkill -TERM -f '^./AWSIM-Demo-Lightweight[.]x86_64$'
    ;;
  autoware)
    set -x
    exec docker exec -it driveguard-dev bash -ic 'autoware_LTerm2 rviz:=false'
    ;;
  *) echo "usage: bash host/local-session.sh {prepare|verify|status|capture|stop-failed-awsim|awsim|autoware}"; exit 2 ;;
esac
