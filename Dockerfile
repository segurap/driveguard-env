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
    ENABLE_VNC=0 \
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

# Defaults preserve configuration A. The B target selects its own pins and path.
ARG PINS_SOURCE=pins.env
ARG LOCK_SOURCE=autoware.lock.repos
ARG AUTOWARE_WORKSPACE=/home/dev/autoware
ENV AUTOWARE_DIR=${AUTOWARE_WORKSPACE}

COPY --chown=dev:dev ${PINS_SOURCE} ${ENV_DIR}/pins.env
COPY --chown=dev:dev scripts/install.sh ${ENV_DIR}/scripts/install.sh
RUN bash ${ENV_DIR}/scripts/install.sh clone
RUN bash ${ENV_DIR}/scripts/install.sh deps

COPY --chown=dev:dev ${LOCK_SOURCE} ${ENV_DIR}/autoware.lock.repos
COPY --chown=dev:dev patches ${ENV_DIR}/patches
RUN bash ${ENV_DIR}/scripts/install.sh source
RUN bash ${ENV_DIR}/scripts/install.sh build

# Existing shell/runner setup sources ~/autoware. B is the only compiled stack
# in a B image; this alias provides that setup path without duplicating it.
RUN if [ "$AUTOWARE_DIR" != "$HOME/autoware" ]; then \
      ln -s "$AUTOWARE_DIR" "$HOME/autoware"; \
    fi

# The B release's dependency setup does not provide the hf command. Install it
# after compilation so this fix can reuse completed Autoware build layers.
ENV PATH=/home/dev/.local/bin:${PATH}
RUN curl --fail --location --silent --show-error https://hf.co/cli/install.sh \
      -o /tmp/install-hf-cli.sh \
    && bash /tmp/install-hf-cli.sh --exclude-skill \
    && /home/dev/.local/bin/hf --help \
    && rm /tmp/install-hf-cli.sh

RUN bash ${ENV_DIR}/scripts/install.sh sim

COPY --chown=dev:dev cyclonedds.xml ${ENV_DIR}/cyclonedds.xml
COPY --chown=dev:dev scripts/launch ${ENV_DIR}/scripts/launch
RUN bash ${ENV_DIR}/scripts/install.sh config && bash ${ENV_DIR}/scripts/install.sh verify

USER root
ARG INSTALL_VNC=0
ARG DEFAULT_ENABLE_VNC=0
ARG TURBOVNC_VERSION=3.1.1
ARG VIRTUALGL_VERSION=3.1

RUN set -e; if [ "$INSTALL_VNC" = "1" ]; then \
    apt-get update && apt-get install -y --no-install-recommends \
    dbus-x11 xauth xterm xfce4 xfce4-terminal x11vnc x11-xserver-utils \
    python3-xdg xdg-utils fonts-dejavu fonts-liberation xfonts-base \
    xserver-xorg-core \
    mesa-utils \
    libxv1 libxrender1 libxtst6 libxi6; \
    cd /tmp; \
    wget -q https://github.com/TurboVNC/turbovnc/releases/download/${TURBOVNC_VERSION}/turbovnc_${TURBOVNC_VERSION}_amd64.deb -O turbovnc.deb; \
    wget -q https://downloads.sourceforge.net/project/virtualgl/${VIRTUALGL_VERSION}/virtualgl_${VIRTUALGL_VERSION}_amd64.deb -O virtualgl.deb; \
    apt-get install -y --no-install-recommends ./turbovnc.deb ./virtualgl.deb; \
    rm -f turbovnc.deb virtualgl.deb; \
    rm -rf /var/lib/apt/lists/*; \
    fi

# The standard image keeps VNC disabled; the VNC variant overrides this at
# build time so it is safe to run from a Runpod template without relying on a
# separately injected ENABLE_VNC variable.
ENV ENABLE_VNC=${DEFAULT_ENABLE_VNC}

# Document the raw TCP interface used by VNC clients. Compose/Runpod still
# controls the actual host port mapping.
EXPOSE 5901/tcp

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD bash -c 'if [ "${ENABLE_VNC:-0}" != "1" ]; then exit 0; fi; xdpyinfo -display "${DISPLAY:-:0}" >/dev/null 2>&1 && (exec 3<>/dev/tcp/127.0.0.1/${VNC_PORT:-5901})'

COPY scripts/start_vnc_optional.sh /tmp/start_vnc_optional.sh
COPY scripts/ensure_nvidia_xorg.sh /tmp/ensure_nvidia_xorg.sh
RUN install -m 0755 /tmp/start_vnc_optional.sh /usr/local/bin/start_vnc_optional.sh \
    && install -m 0755 /tmp/ensure_nvidia_xorg.sh /usr/local/bin/ensure_nvidia_xorg.sh \
    && rm -f /tmp/start_vnc_optional.sh /tmp/ensure_nvidia_xorg.sh

USER dev
ENTRYPOINT ["/usr/local/bin/start_vnc_optional.sh"]
CMD ["sleep", "infinity"]
