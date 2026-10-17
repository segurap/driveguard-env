SHELL := /bin/bash

COMPOSE ?= docker compose
VNC_IMAGE ?= driveguard-dev-vnc:latest
ECR_VNC_IMAGE ?= public.ecr.aws/n7n3k6p6/driveguard-env:vnc-latest
PUSH_IMAGE ?=

.PHONY: help check check-native-builder build build-standard build-vnc build-all push-vnc

help:
	@printf '%s\n' \
		'DriveGuard Docker targets:' \
		'  make check           Validate scripts and Compose files' \
		'  make build           Build the standard NVIDIA runtime image' \
		'  make build-vnc       Build the Runpod/NVIDIA VNC image' \
		'  make build-all       Build both NVIDIA runtime images' \
		'  make push-vnc PUSH_IMAGE=registry/name:tag' \
		'                       Publish the locally built VNC image' \
		'  Runpod image: $(ECR_VNC_IMAGE)' \
		'' \
		'Override: COMPOSE="docker compose"'

check:
	bash -n scripts/start_vnc_optional.sh
	$(COMPOSE) config --quiet

check-native-builder:
	@builder_platform="$$(docker info --format '{{.OSType}}/{{.Architecture}}')"; \
		test "$$builder_platform" = "linux/x86_64" || { \
			echo "Build requires a native linux/x86_64 Docker engine; found $$builder_platform."; \
			echo "Build on a Linux/AMD64 host, push the image, then deploy it on Runpod."; \
			exit 2; \
		}

build: build-standard

build-standard: check-native-builder
	$(COMPOSE) build driveguard

build-vnc: check-native-builder
	$(COMPOSE) build driveguard-vnc

build-all: check-native-builder
	$(COMPOSE) build driveguard driveguard-vnc

push-vnc:
	@test -n "$(PUSH_IMAGE)" || { echo 'Set PUSH_IMAGE, for example: make push-vnc PUSH_IMAGE=$(ECR_VNC_IMAGE)'; exit 2; }
	docker image inspect "$(VNC_IMAGE)" >/dev/null
	docker tag "$(VNC_IMAGE)" "$(PUSH_IMAGE)"
	docker push "$(PUSH_IMAGE)"
