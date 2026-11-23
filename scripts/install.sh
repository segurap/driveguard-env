#!/usr/bin/env bash
# Installs Autoware + AWSIM at the versions in pins.env and autoware.lock.repos.
# The Dockerfile runs one stage per RUN, so a failed stage doesn't redo the earlier ones.
# Also works by hand on a plain Ubuntu 22.04 machine:  bash scripts/install.sh all
#
# Stages follow the steps in autoware_awsim_setup.md:
#   clone   Step 2      Autoware repo at the pinned commit
#   deps    Steps 3-4   Ansible: ROS 2 Humble, CUDA, TensorRT, ML models
#   source  Step 5      the 31 source repos at their locked commits + DriveGuard patches + rosdep
#   build   Step 6      colcon build (about an hour)
#   sim     Steps 8,10a AWSIM, Shinjuku map, CenterPoint v3.0 swap
#   config  Step 7B     CycloneDDS config, shell environment, launch scripts
set -eo pipefail

ENV_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Overridable for a second Autoware workspace (configuration comparison, README):
#   AUTOWARE_DIR=$HOME/autoware-b PINS_FILE=$ENV_DIR/pins-b.env LOCK_FILE=$ENV_DIR/autoware-b.lock.repos \
#     bash scripts/install.sh clone
PINS_FILE="${PINS_FILE:-$ENV_DIR/pins.env}"
LOCK_FILE="${LOCK_FILE:-$ENV_DIR/autoware.lock.repos}"
source "$PINS_FILE"
AUTOWARE_DIR="${AUTOWARE_DIR:-$HOME/autoware}"
MODELS_DIR="$HOME/autoware_data/ml_models"
export PATH="$HOME/.local/bin:$PATH"

step() { printf '\n\e[1;34m== %s\e[0m\n' "$*"; }

# Same build environment ~/.bashrc gets from Ansible; RUN steps and non-interactive shells don't read ~/.bashrc
build_env() {
    export PATH="/usr/local/cuda/bin:$PATH"
    export LD_LIBRARY_PATH="/usr/local/cuda/lib64:/opt/acados/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export CMAKE_PREFIX_PATH="/opt/acados${CMAKE_PREFIX_PATH:+:$CMAKE_PREFIX_PATH}"
    export ACADOS_SOURCE_DIR="/opt/acados"
    export CCACHE_DIR="$HOME/.ccache"
    export CC="/usr/lib/ccache/gcc"
    export CXX="/usr/lib/ccache/g++"
    export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
    source /opt/ros/humble/setup.bash
}

stage_clone() {
    step "Autoware repo at $AUTOWARE_COMMIT"
    [ -d "$AUTOWARE_DIR/.git" ] || git clone https://github.com/autowarefoundation/autoware.git "$AUTOWARE_DIR"
    git -C "$AUTOWARE_DIR" fetch --quiet origin
    git -C "$AUTOWARE_DIR" checkout --quiet --detach "$AUTOWARE_COMMIT"
}

stage_deps() {
    step "Ansible: ROS 2 Humble, CUDA, TensorRT, ML models (30-60 min)"
    cd "$AUTOWARE_DIR"
    bash ansible/scripts/install-ansible.sh
    ansible-galaxy collection install -f -r ansible-galaxy-requirements.yaml
    # Drivers come from the host; a container can't install them
    ansible-playbook autoware.dev_env.install_dev_env -e cuda_install_drivers=false
}

# patches/<repo path>/*.patch fix Autoware bugs we hit at the pinned commits (see patches/README.md).
# Each is applied with git apply in src/<repo path>; one that is already applied is skipped, one that doesn't fit fails.
apply_patches() {
    local p repo
    while IFS= read -r p; do
        repo="$(dirname "${p#"$ENV_DIR/patches/"}")"
        if git -C "src/$repo" apply --reverse --check "$p" 2>/dev/null; then
            echo "  already applied: $repo/$(basename "$p")"
        else
            git -C "src/$repo" apply "$p"
            echo "  applied: $repo/$(basename "$p")"
        fi
    done < <(find "$ENV_DIR/patches" -name '*.patch' | sort)
}

stage_source() {
    step "Source repos at locked commits + rosdep"
    cd "$AUTOWARE_DIR"
    build_env
    mkdir -p src
    vcs import --force src < "$LOCK_FILE"
    apply_patches
    sudo apt-get update
    rosdep update
    rosdep install -y --from-paths src --ignore-src --rosdistro humble
}

stage_build() {
    step "colcon build (about an hour)"
    cd "$AUTOWARE_DIR"
    build_env
    # -j4 x 8 workers keeps the CUDA packages from running out of RAM (peak about 9 GB)
    MAKEFLAGS="-j4" colcon build --symlink-install --parallel-workers 8 \
        --cmake-args -DCMAKE_BUILD_TYPE=Release
}

fetch_zip() {  # url sha256 dest_dir
    local zip
    zip="/tmp/$(basename "$1")"
    wget -q --show-progress -O "$zip" "$1"
    echo "$2  $zip" | sha256sum -c -
    mkdir -p "$3"
    unzip -q -o "$zip" -d "$3"
    rm -f "$zip"
}

stage_sim() {
    step "AWSIM v2.0.1 Lightweight + Shinjuku map"
    fetch_zip "$AWSIM_URL" "$AWSIM_SHA256" "$HOME/awsim"
    chmod +x "$HOME/awsim/AWSIM-Demo-Lightweight/AWSIM-Demo-Lightweight.x86_64"
    fetch_zip "$MAP_URL" "$MAP_SHA256" "$HOME/autoware_map"

    step "CenterPoint $CENTERPOINT_REVISION (replaces the v4.1 bundle Ansible downloaded)"
    if [ -d "$MODELS_DIR/lidar_centerpoint" ] && [ ! -d "$MODELS_DIR/lidar_centerpoint_v4.1" ]; then
        mv "$MODELS_DIR/lidar_centerpoint" "$MODELS_DIR/lidar_centerpoint_v4.1"
    fi
    hf download AutowareFoundation/lidar_centerpoint --revision "$CENTERPOINT_REVISION" \
        --local-dir "$MODELS_DIR/lidar_centerpoint"
}

stage_config() {
    step "CycloneDDS config, shell environment, launch scripts"
    cp "$ENV_DIR/cyclonedds.xml" "$HOME/cyclonedds.xml"
    mkdir -p "$HOME/.local/bin"
    install -m 0755 "$ENV_DIR"/scripts/launch/* "$HOME/.local/bin/"
    grep -q 'DriveGuard environment' "$HOME/.bashrc" || cat >> "$HOME/.bashrc" <<'EOF'

# DriveGuard environment (added by driveguard-env/scripts/install.sh)
export PATH="/usr/local/cuda/bin:$HOME/.local/bin:$PATH"
export LD_LIBRARY_PATH="/usr/local/cuda/lib64:/opt/acados/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export CMAKE_PREFIX_PATH="/opt/acados${CMAKE_PREFIX_PATH:+:$CMAKE_PREFIX_PATH}"
export ACADOS_SOURCE_DIR="/opt/acados"
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI=file://$HOME/cyclonedds.xml
source /opt/ros/humble/setup.bash
[ -f "$HOME/autoware/install/setup.bash" ] && source "$HOME/autoware/install/setup.bash"
[ -f "$HOME/driveguard_ws/install/setup.bash" ] && source "$HOME/driveguard_ws/install/setup.bash"
# Use whichever host X display is shared into the container
for _x in /tmp/.X11-unix/X*; do [ -S "$_x" ] && export DISPLAY=":${_x##*X}" && break; done; unset _x
EOF
    mkdir -p "$HOME/driveguard_ws/src"
}

stage_verify() {
    step "Verify"
    local ok=1
    check() { if eval "$2" >/dev/null 2>&1; then printf '  OK    %s\n' "$1"; else printf '  FAIL  %s\n' "$1"; ok=0; fi; }
    check "Autoware at pinned commit" "[ \"\$(git -C $AUTOWARE_DIR rev-parse HEAD)\" = $AUTOWARE_COMMIT ]"
    for p in $(find "$ENV_DIR/patches" -name '*.patch' | sort); do
        check "Patch $(basename "$p")" "git -C $AUTOWARE_DIR/src/$(dirname "${p#"$ENV_DIR/patches/"}") apply --reverse --check $p"
    done
    check "ROS 2 Humble" "[ -f /opt/ros/humble/setup.bash ]"
    check "CUDA nvcc" "[ -x /usr/local/cuda/bin/nvcc ]"
    check "Autoware built" "[ -f $AUTOWARE_DIR/install/setup.bash ]"
    check "CenterPoint $CENTERPOINT_REVISION" "[ -f $MODELS_DIR/lidar_centerpoint/centerpoint_tiny_ml_package.param.yaml ]"
    check "AWSIM" "[ -x $HOME/awsim/AWSIM-Demo-Lightweight/AWSIM-Demo-Lightweight.x86_64 ]"
    check "Shinjuku map" "[ -f $HOME/autoware_map/Shinjuku-Map/map/lanelet2_map.osm ]"
    check "CycloneDDS config" "[ -f $HOME/cyclonedds.xml ]"
    [ "$ok" = 1 ]
}

case "${1:-}" in
    clone|deps|source|build|sim|config|verify) "stage_$1" ;;
    all) stage_clone; stage_deps; stage_source; stage_build; stage_sim; stage_config; stage_verify ;;
    *) echo "usage: $0 {clone|deps|source|build|sim|config|verify|all}"; exit 2 ;;
esac
