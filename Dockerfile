# DriveGuard dev environment: Autoware + AWSIM, pinned to the team's reference versions.
# Build through docker compose (see README); the first build takes about 2 hours.
# Each stage is its own layer, so a failed or changed stage rebuilds only from that point on.
# Editing pins.env or scripts/install.sh rebuilds everything, which is what a pin bump should do.
FROM ubuntu:22.04

ARG USER_UID=1000
ARG USER_GID=1000
ENV DEBIAN_FRONTEND=noninteractive \
    NVIDIA_VISIBLE_DEVICES=all \
    NVIDIA_DRIVER_CAPABILITIES=all

RUN apt-get update && apt-get install -y --no-install-recommends \
        sudo git ca-certificates curl wget unzip tmux x11-utils iproute2 procps \
        libvulkan1 mesa-vulkan-drivers locales \
    && locale-gen en_US.UTF-8 \
    && groupadd --gid "$USER_GID" dev \
    && useradd --uid "$USER_UID" --gid "$USER_GID" --create-home --shell /bin/bash dev \
    && echo "dev ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/dev \
    && echo 'Defaults env_keep += "DEBIAN_FRONTEND"' >> /etc/sudoers.d/dev \
    && rm -rf /var/lib/apt/lists/*
ENV LANG=en_US.UTF-8

USER dev
WORKDIR /home/dev
ENV ENV_DIR=/home/dev/driveguard-env

COPY --chown=dev:dev pins.env ${ENV_DIR}/pins.env
COPY --chown=dev:dev scripts/install.sh ${ENV_DIR}/scripts/install.sh
RUN bash ${ENV_DIR}/scripts/install.sh clone
RUN bash ${ENV_DIR}/scripts/install.sh deps

COPY --chown=dev:dev autoware.lock.repos ${ENV_DIR}/autoware.lock.repos
COPY --chown=dev:dev patches ${ENV_DIR}/patches
RUN bash ${ENV_DIR}/scripts/install.sh source
ARG DRIVEGUARD_BUILD_WORKERS=8
ARG DRIVEGUARD_BUILD_JOBS=4
RUN DRIVEGUARD_BUILD_WORKERS=${DRIVEGUARD_BUILD_WORKERS} DRIVEGUARD_BUILD_JOBS=${DRIVEGUARD_BUILD_JOBS} \
    bash ${ENV_DIR}/scripts/install.sh build

RUN bash ${ENV_DIR}/scripts/install.sh sim

COPY --chown=dev:dev cyclonedds.xml ${ENV_DIR}/cyclonedds.xml
COPY --chown=dev:dev scripts/launch ${ENV_DIR}/scripts/launch
RUN bash ${ENV_DIR}/scripts/install.sh config && bash ${ENV_DIR}/scripts/install.sh verify

CMD ["sleep", "infinity"]
