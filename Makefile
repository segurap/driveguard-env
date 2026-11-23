SHELL := /bin/bash

COMPOSE ?= docker compose
VNC_IMAGE ?= driveguard-dev-vnc:latest
GHCR_IMAGE ?= ghcr.io/snkthk/driveguard-env
GHCR_TAG ?= vnc-$(shell git rev-parse --short=12 HEAD)
B_VNC_IMAGE ?= driveguard-dev-vnc-b:latest
B_GHCR_TAG ?= vnc-b-$(shell git rev-parse --short=12 HEAD)
ECR_VNC_IMAGE ?= public.ecr.aws/n7n3k6p6/driveguard-env:vnc-latest
AWS_REGION ?= us-east-2
AWS_PROFILE ?= driveguard
REPO_BRANCH ?= main
AWS_CLI = $(if $(strip $(AWS_PROFILE)),aws --profile "$(AWS_PROFILE)",env -u AWS_PROFILE aws)
AWS_ACCOUNT_ID ?=
ECR_REPOSITORY ?= driveguard-env
PUBLIC_ECR_ALIAS ?= n7n3k6p6
BUILDER_ENV ?= ../driveguard-builder.env
GITHUB_TOKEN_FILE ?= ../github_access_token.env
PUSH_IMAGE ?=

export AWS_PROFILE REPO_BRANCH

.PHONY: push-vnc-ghcr build-vnc-b push-vnc-b-ghcr

.PHONY: help check check-native-builder check-vnc build build-standard build-vnc build-all run-standard run-vnc aws-login aws-whoami ecr-login push-vnc push-vnc-public push-vnc-public-existing push-vnc-ecr prepare-git-token launch-aws-builder

help:
	@printf '%s\n' \
		'DriveGuard Docker targets:' \
		'  make check           Validate scripts and Compose files' \
		'  make build           Build the standard NVIDIA runtime image' \
		'  make build-vnc       Build the Runpod/NVIDIA VNC image' \
		'  make build-vnc-b     Build a standalone configuration B VNC image' \
		'  make push-vnc-b-ghcr Publish the existing B image to GHCR' \
		'  make build-all       Build both NVIDIA runtime images' \
		'  make run-standard    Start the standard host-X11 Compose service' \
		'  make run-vnc         Start the Runpod/VNC Compose service' \
		'  make push-vnc PUSH_IMAGE=registry/name:tag' \
		'                       Publish the locally built VNC image' \
		'  make push-vnc-public  Publish to the existing public ECR repo' \
		'  make push-vnc-ghcr    Publish an existing VNC image to GHCR' \
		'  make ecr-login AWS_REGION=us-east-2' \
		'                       Log in to private AWS ECR' \
		'  make aws-login       Browser login for temporary AWS credentials' \
		'  make push-vnc-ecr AWS_REGION=us-east-2' \
		'                       Tag and push VNC image to private ECR' \
		'  make launch-aws-builder' \
		'                       Launch EC2 builder from main' \
		'  make launch-aws-builder REPO_BRANCH=runpod-vnc-ecr' \
		'                       Launch from another Git branch' \
		'  make prepare-git-token' \
		'                       Legacy: store parent Git token in encrypted SSM' \
		'  Runpod image: $(ECR_VNC_IMAGE)' \
		'' \
		'Override: COMPOSE="docker compose"'

check:
	bash -n scripts/start_vnc_optional.sh
	bash -n scripts/ensure_nvidia_xorg.sh
	bash -n scripts/aws/launch-build-instance.sh
	bash -n scripts/aws/publish-git-token-to-ssm.sh
	bash -n scripts/launch/autoware_common.sh
	bash -n scripts/launch/autoware_LTerm1
	bash -n scripts/launch/autoware_LTerm2
	$(COMPOSE) config --quiet
	@grep -q 'ParticipantIndex>auto' cyclonedds.xml
	@grep -q 'DEFAULT_ENABLE_VNC: 1' docker-compose.yml

check-vnc: check
	@$(COMPOSE) --profile vnc config --quiet
	@echo 'VNC Compose configuration is valid'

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

build-vnc-b: check-native-builder
	docker build --platform linux/amd64 \
		--build-arg PINS_SOURCE=pins-b.env \
		--build-arg LOCK_SOURCE=autoware-b.lock.repos \
		--build-arg AUTOWARE_WORKSPACE=/home/dev/autoware-b \
		--build-arg INSTALL_VNC=1 --build-arg DEFAULT_ENABLE_VNC=1 \
		--tag "$(B_VNC_IMAGE)" .

push-vnc-b-ghcr:
	$(MAKE) push-vnc VNC_IMAGE="$(B_VNC_IMAGE)" PUSH_IMAGE="$(GHCR_IMAGE):$(B_GHCR_TAG)"

build-all: check-native-builder
	$(COMPOSE) build driveguard driveguard-vnc

run-standard:
	$(COMPOSE) --profile standard up -d driveguard

run-vnc:
	@test -n "$(VNC_PASSWORD)" || { echo 'Set VNC_PASSWORD before starting the VNC service'; exit 2; }
	VNC_PASSWORD="$(VNC_PASSWORD)" $(COMPOSE) --profile vnc up -d driveguard-vnc

aws-login:
	$(AWS_CLI) login --region "$(AWS_REGION)"

aws-whoami:
	$(AWS_CLI) sts get-caller-identity --region "$(AWS_REGION)"

ecr-login:
	@test -n "$(AWS_ACCOUNT_ID)" || { echo 'Set AWS_ACCOUNT_ID, or use: AWS_ACCOUNT_ID=$$(aws sts get-caller-identity --query Account --output text)'; exit 2; }
	set -o pipefail; $(AWS_CLI) ecr get-login-password --region "$(AWS_REGION)" | docker login --username AWS --password-stdin "$(AWS_ACCOUNT_ID).dkr.ecr.$(AWS_REGION).amazonaws.com"

push-vnc-ecr: build-vnc ecr-login
	@test -n "$(AWS_ACCOUNT_ID)" || { echo 'Set AWS_ACCOUNT_ID'; exit 2; }
	$(AWS_CLI) ecr describe-repositories --repository-names "$(ECR_REPOSITORY)" --region "$(AWS_REGION)" >/dev/null 2>&1 || \
		$(AWS_CLI) ecr create-repository --repository-name "$(ECR_REPOSITORY)" --region "$(AWS_REGION)" >/dev/null
	docker tag "$(VNC_IMAGE)" "$(AWS_ACCOUNT_ID).dkr.ecr.$(AWS_REGION).amazonaws.com/$(ECR_REPOSITORY):vnc-latest"
	docker push "$(AWS_ACCOUNT_ID).dkr.ecr.$(AWS_REGION).amazonaws.com/$(ECR_REPOSITORY):vnc-latest"

launch-aws-builder:
	@test -f "$(BUILDER_ENV)" || { echo 'Builder config not found: $(BUILDER_ENV)'; exit 2; }
	@test -f "$(GITHUB_TOKEN_FILE)" || { echo 'Git token file not found: $(GITHUB_TOKEN_FILE)'; exit 2; }
	set -a; . "$(BUILDER_ENV)"; . "$(GITHUB_TOKEN_FILE)"; set +a; bash scripts/aws/launch-build-instance.sh

prepare-git-token:
	BUILDER_ENV="$(BUILDER_ENV)" bash scripts/aws/publish-git-token-to-ssm.sh

push-vnc:
	@test -n "$(PUSH_IMAGE)" || { echo 'Set PUSH_IMAGE, for example: make push-vnc PUSH_IMAGE=$(ECR_VNC_IMAGE)'; exit 2; }
	docker image inspect "$(VNC_IMAGE)" >/dev/null
	docker tag "$(VNC_IMAGE)" "$(PUSH_IMAGE)"
	docker push "$(PUSH_IMAGE)"

push-vnc-public: build-vnc push-vnc-public-existing

# Authenticate with docker login ghcr.io first. No rebuild and no latest overwrite.
push-vnc-ghcr:
	$(MAKE) push-vnc PUSH_IMAGE="$(GHCR_IMAGE):$(GHCR_TAG)"

push-vnc-public-existing:
	docker image inspect "$(VNC_IMAGE)" >/dev/null
	set -o pipefail; $(AWS_CLI) ecr-public get-login-password --region us-east-1 | docker login --username AWS --password-stdin public.ecr.aws
	docker tag "$(VNC_IMAGE)" "public.ecr.aws/$(PUBLIC_ECR_ALIAS)/$(ECR_REPOSITORY):vnc-latest"
	docker push "public.ecr.aws/$(PUBLIC_ECR_ALIAS)/$(ECR_REPOSITORY):vnc-latest"
