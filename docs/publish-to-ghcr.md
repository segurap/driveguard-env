# Publish DriveGuard images to GitHub Container Registry

Use `ghcr.io/snkthk/driveguard-env` to store images independently of Runpod
Pods. Source and build instructions stay in Git; image layers live in GHCR.
AWS is not required. Run these Bash commands on a machine with a Docker engine
and access to the image you want to publish.

For an AWS CPU builder, source-snapshot transfer, `sudo docker` authentication,
and explicit snapshot tags, follow [Build B on AWS](build-b-on-aws.md).

## Published B snapshot used for configuration comparison

**A** is the team's existing reference snapshot, top-level commit
`c2005594240cc60d7e143f4ddbbb5d266a8ee019`, with Core **1.9.0**, Universe
**0.52.1**, and Launch **0.52.0** pinned in `pins.env` / `autoware.lock.repos`.
The [source-tag lookup receipt](evidence/a-source-tags-20261116.txt) verifies the
component labels; A has no exact top-level release-tag match. **B** is the
older Autoware **1.8.0** release configuration described below.

The completed session built B on EC2 and deployed this image on a separate
Runpod GPU Pod:

```text
ghcr.io/snkthk/driveguard-env:vnc-b-snapshot-20261115T162658Z
```

B's top-level Autoware source is
`5b27e88e84683deb4afaf0aa917f80082a608871` (Autoware 1.8.0; Core 1.8.0,
Universe 0.51.0, Launch 0.51.0). Baseline `recorded-b-full-001` and LiDAR run
`recorded-b-lidar-001` completed with passing configured verdicts and verified
downloads. The comparison evidence and its limitations belong in `driveguard`.
This is a recorded deployment, not an assertion that the tag will never change.
Use the resolved digest for an exact future deployment.

Registry inspection on 2026-11-16 confirmed the OCI index digest
`sha256:77fe4317e01b8f3d629a5bd57226afee7d1945270a7928beb3bc899e4cb28405`
and a `linux/amd64` runtime manifest. Use this deployment reference:

```text
ghcr.io/snkthk/driveguard-env@sha256:77fe4317e01b8f3d629a5bd57226afee7d1945270a7928beb3bc899e4cb28405
```

The [inspection receipt](evidence/b-image-manifest-20261116.txt) distinguishes
the runtime manifest from the image's attestation manifest.

Importing A from ECR into GHCR is optional and was not required to build B.
The procedure below remains available when a registry migration is wanted.

## Authenticate

Use a GitHub personal access token (classic) with `write:packages` and permission
to publish under `snkthk`. Authorize it for organization SSO if required.
Enter the token at the hidden prompt, not in a committed file or command line:

```bash
read -r -p 'GitHub username: ' GHCR_USER
read -r -s -p 'GHCR token: ' GHCR_TOKEN
printf '\n'
printf '%s' "$GHCR_TOKEN" | docker login ghcr.io -u "$GHCR_USER" --password-stdin
unset GHCR_TOKEN
```

## Publish an existing image

There is no need to recompile A just to change registries. If the existing image
is available from public ECR, pull and publish those same layers:

```bash
set -e
docker pull public.ecr.aws/n7n3k6p6/driveguard-env:vnc-latest
docker image inspect public.ecr.aws/n7n3k6p6/driveguard-env:vnc-latest \
  --format '{{json .RepoDigests}}'
# Use a unique descriptive tag; do not attribute this old image to a new Git revision.
make push-vnc-ghcr \
  VNC_IMAGE=public.ecr.aws/n7n3k6p6/driveguard-env:vnc-latest \
  GHCR_TAG=vnc-a-import-$(date -u +%Y%m%dT%H%M%SZ)
```

Record the source digest printed by inspect and the destination digest printed
by push. A running Pod is not a registry: files changed there are not included
when you pull the original image. Publish from a Docker-capable builder; a Pod
does not necessarily expose a Docker daemon.

## Build and publish a new image

On a native Linux AMD64 builder with sufficient RAM and disk:

```bash
make check
make build-vnc
make push-vnc-ghcr
```

The default tag is `vnc-<12-character Git revision>`. Build from a clean checkout
so that tag identifies the source, and use a new tag for each build. GHCR tags
can be overwritten; use the pushed digest for an exact deployment identity.
`GHCR_IMAGE` and `GHCR_TAG` can be overridden. The publishing target uploads an
existing local image; it does not build one or change `latest`.

## Standalone B image

The default build still creates A. To compile and publish only B instead, use
the same Dockerfile with B's pins, source lock, and workspace selected:

```bash
set -e
make check
make build-vnc-b
# Verify image contents without requiring a GPU or starting VNC.
docker run --rm --entrypoint bash driveguard-dev-vnc-b:latest -c '
  set -e
  test "$AUTOWARE_DIR" = /home/dev/autoware-b
  test -f "$AUTOWARE_DIR/install/setup.bash"
  test "$(readlink -f /home/dev/autoware)" = "$AUTOWARE_DIR"
  source /home/dev/driveguard-env/pins.env
  test "$(git -C "$AUTOWARE_DIR" rev-parse HEAD)" = "$AUTOWARE_COMMIT"
  source /opt/ros/humble/setup.bash
  source "$AUTOWARE_DIR/install/setup.bash"
  ros2 pkg prefix autoware_launch
'
make push-vnc-b-ghcr
```

The destination is `ghcr.io/snkthk/driveguard-env:vnc-b-<12-character Git revision>`.
Override `B_GHCR_TAG` for a unique build tag when rebuilding the same revision.
The image has only one compiled workspace, `/home/dev/autoware-b`, plus the
compatibility symlink `/home/dev/autoware`. Its installed `pins.env` and
`autoware.lock.repos` contain B's selected inputs. B runs all installation stages,
including dependency installation and simulator/model setup; it does not require
an A image. The B release's dependency installation may differ from A's, so
record runtime versions when interpreting cross-image comparisons.

For Runpod, use the B tag or pushed digest, NVIDIA GPU, and TCP port `22` for
SSH-based operation; add TCP `5901` when live VNC viewing is needed. Use
`ENABLE_VNC=1`, `ENABLE_VIRTUALGL=0`, and a nonempty `VNC_PASSWORD` of at most
eight characters. Do not mount a volume over `/home/dev` or either Autoware path,
which would hide the compiled workspace. Place persistent results on a separate
mount and copy them out before terminating the Pod.

After starting the B image on a GPU Pod, verify `nvidia-smi` and the VNC display,
then build the DriveGuard runner as documented in its repository and run:

```bash
bash ~/driveguard_ws/src/driveguard/driveguard_scenario_runner/run.sh \
  --stack-config "$HOME/driveguard_ws/src/driveguard/driveguard_scenario_runner/driveguard_scenario_runner/configs/autoware-b.yaml"
```

Use the LiDAR dropout scenario and comparison runbook for subsequent evidence.
A successful future image build and contents check do not by themselves validate
GPU rendering, TensorRT engine creation, or B's compatibility with CenterPoint
v3.0 models. The selected baseline and LiDAR runs above provide runtime evidence
for this published snapshot; every new image still needs its own real runs.

## Use the image on Runpod

Set the Pod's container image to the published address, for example:

```text
ghcr.io/snkthk/driveguard-env@sha256:77fe4317e01b8f3d629a5bd57226afee7d1945270a7928beb3bc899e4cb28405
```

For reproducibility, use `ghcr.io/snkthk/driveguard-env@sha256:<pushed-digest>`.
Keep the same VNC, GPU, and port settings documented in the README.

New GHCR packages are private by default. For a private image, configure the
Pod's registry credentials using the GitHub username and a separate classic
token with `read:packages` and access to the package. Alternatively, intentionally
make the package public in its GitHub package settings, then verify anonymous
pull access. Publishing does not automatically make it public.

In GitHub's package settings, connect the package to `segurap/driveguard-env`
for discoverability. Pushing from the command line does not automatically link
it just because the names match.

Verify the image exists before terminating a builder or Pod:

```bash
docker buildx imagetools inspect ghcr.io/snkthk/driveguard-env:YOUR_TAG
```

Official reference: [Working with the Container registry](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).
