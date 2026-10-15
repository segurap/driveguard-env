SHELL := /bin/bash

COMPOSE ?= docker compose
VNC_IMAGE ?= driveguard-dev-vnc:latest
PUSH_IMAGE ?=
OSX_IMAGE ?=

.PHONY: help check check-native-builder build build-standard build-vnc build-all osx-up osx-down push-vnc

help:
	@printf '%s\n' \
		'DriveGuard Docker targets:' \
		'  make check           Validate scripts and Compose files' \
		'  make build           Build the standard NVIDIA runtime image' \
		'  make build-vnc       Build the Runpod/NVIDIA VNC image' \
		'  make build-all       Build both NVIDIA runtime images' \
		'  make osx-up OSX_IMAGE=registry/name:tag' \
		'                       Pull and start the macOS VNC smoke test' \
		'  make osx-down        Stop the macOS VNC smoke test' \
		'  make push-vnc PUSH_IMAGE=registry/name:tag' \
		'' \
		'Override: COMPOSE="docker compose"'

check:
	bash -n scripts/start_vnc_optional.sh
	$(COMPOSE) config --quiet
	DRIVEGUARD_VNC_IMAGE=driveguard-dev-vnc:check $(COMPOSE) -f compose.osx.yml config --quiet

check-native-builder:
	@builder_platform="$$(docker info --format '{{.OSType}}/{{.Architecture}}')"; \
		test "$$builder_platform" = "linux/x86_64" || { \
			echo "Build requires a native linux/x86_64 Docker engine; found $$builder_platform."; \
			echo "Build on the Linux/AMD64 host, push the image, then use make osx-up OSX_IMAGE=registry/name:tag."; \
			exit 2; \
		}

build: build-standard

build-standard: check-native-builder
	$(COMPOSE) build driveguard

build-vnc: check-native-builder
	$(COMPOSE) build driveguard-vnc

build-all: check-native-builder
	$(COMPOSE) build driveguard driveguard-vnc

osx-up:
	@test -n "$(OSX_IMAGE)" || { echo 'Set OSX_IMAGE to the published VNC image, for example: make osx-up OSX_IMAGE=ghcr.io/org/driveguard:vnc'; exit 2; }
	DRIVEGUARD_VNC_IMAGE="$(OSX_IMAGE)" $(COMPOSE) -f compose.osx.yml up --pull always --no-build driveguard-vnc-osx

osx-down:
	$(COMPOSE) -f compose.osx.yml down

push-vnc:
	@test -n "$(PUSH_IMAGE)" || { echo 'Set PUSH_IMAGE, for example: make push-vnc PUSH_IMAGE=ghcr.io/org/driveguard:vnc'; exit 2; }
	docker image inspect "$(VNC_IMAGE)" >/dev/null
	docker tag "$(VNC_IMAGE)" "$(PUSH_IMAGE)"
	docker push "$(PUSH_IMAGE)"
