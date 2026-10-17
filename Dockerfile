# DriveGuard dev environment: Autoware + AWSIM, pinned to the team's reference versions.
# Build through docker compose (see README); the first build takes about 2 hours.
# Each stage is its own layer, so a failed or changed stage rebuilds only from that point on.
# Editing pins.env or scripts/install.sh rebuilds everything, which is what a pin bump should do.
FROM ubuntu:22.04

ARG USER_UID=1000
ARG USER_GID=1000
ENV DEBIAN_FRONTEND=noninteractive \
    NVIDIA_VISIBLE_DEVICES=all \
    NVIDIA_DRIVER_CAPABILITIES=all \
    PATH=/opt/TurboVNC/bin:/opt/VirtualGL/bin:${PATH}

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
RUN bash ${ENV_DIR}/scripts/install.sh build

RUN bash ${ENV_DIR}/scripts/install.sh sim

COPY --chown=dev:dev cyclonedds.xml ${ENV_DIR}/cyclonedds.xml
COPY --chown=dev:dev scripts/launch ${ENV_DIR}/scripts/launch
RUN bash ${ENV_DIR}/scripts/install.sh config && bash ${ENV_DIR}/scripts/install.sh verify

USER root
ARG INSTALL_VNC=0
ARG TURBOVNC_VERSION=3.1.1
ARG VIRTUALGL_VERSION=3.1

RUN if [ "$INSTALL_VNC" = "1" ]; then \
    apt-get update && apt-get install -y --no-install-recommends \
    dbus-x11 xauth xterm openbox x11vnc \
    xserver-xorg-core xserver-xorg-video-dummy \
    mesa-utils \
    libxv1 libxrender1 libxtst6 libxi6; \
    cd /tmp; \
    wget -q https://github.com/TurboVNC/turbovnc/releases/download/${TURBOVNC_VERSION}/turbovnc_${TURBOVNC_VERSION}_amd64.deb -O turbovnc.deb; \
    wget -q https://downloads.sourceforge.net/project/virtualgl/${VIRTUALGL_VERSION}/virtualgl_${VIRTUALGL_VERSION}_amd64.deb -O virtualgl.deb; \
    apt-get install -y --no-install-recommends ./turbovnc.deb ./virtualgl.deb; \
    rm -f turbovnc.deb virtualgl.deb; \
    rm -rf /var/lib/apt/lists/*; \
    fi

COPY scripts/start_vnc_optional.sh /tmp/start_vnc_optional.sh
RUN install -m 0755 /tmp/start_vnc_optional.sh /usr/local/bin/start_vnc_optional.sh \
    && rm -f /tmp/start_vnc_optional.sh

USER dev
ENTRYPOINT ["/usr/local/bin/start_vnc_optional.sh"]
CMD ["sleep", "infinity"]
