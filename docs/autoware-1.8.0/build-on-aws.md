# Build Autoware B on AWS and publish to GHCR

Build a standalone configuration B image on an AWS EC2 CPU instance, store it
in `ghcr.io/snkthk/driveguard-env`, and validate it afterward on a Runpod GPU Pod.
The CPU builder does not need an NVIDIA GPU, driver, or NVIDIA Container Toolkit.

## Scope and evidence

As reviewed on November 16, 2026, the corrected standalone B image has been built,
published to GHCR, deployed on a Runpod GPU, and used for passing baseline and
LiDAR-dropout scenarios. The first EC2 attempt passed compilation but failed in
`install.sh sim` because `hf` was missing; the Dockerfile fix installs that CLI
before simulator/model setup. The operator reported completing the retry and
publication. The deployed image reference and downloaded run evidence support
the successful runtime outcome; this does not mean every verification command
below has a retained console transcript.

Published B snapshot used for these runs:

```text
ghcr.io/snkthk/driveguard-env:vnc-b-snapshot-20261115T162658Z
```

The image tag was read back from the B Pod configuration during documentation
review. A subsequent registry inspection verified the OCI index digest and its
`linux/amd64` runtime manifest; see the [inspection receipt](verification/image-manifest.txt).

```text
ghcr.io/snkthk/driveguard-env@sha256:77fe4317e01b8f3d629a5bd57226afee7d1945270a7928beb3bc899e4cb28405
```

A tag is mutable. Use the digest for this exact snapshot and record a new
resolved digest for future builds.

| Stage | Status |
| --- | --- |
| EC2 Ubuntu x86-64 builder and storage | Verified |
| Docker hello-world, Buildx, Compose | Passed |
| Source archive transfer and SHA-256 | Passed |
| Shell syntax and Compose configuration | Passed |
| LiDAR patch on upstream launch 0.51.0 | Forward apply and reverse check passed |
| Autoware compilation stage | Completed in first EC2 attempt |
| First simulator/assets setup | Failed: `hf: command not found` |
| Corrected B image build | Completed; published image successfully deployed |
| All standalone image-check command transcripts | Not all retained in this repo; commands below remain a verification recipe |
| GHCR publication | Completed; snapshot reference above used by Runpod |
| Exact registry digest receipt | Verified 2026-11-16; OCI index and AMD64 manifest recorded above |
| Runpod GPU/display and B baseline | Passed: `recorded-b-full-001` |
| B LiDAR-dropout scenario | Passed configured criterion: `recorded-b-lidar-001`; 100 reported dropped scans |
| A/B comparison reports | Prepared in `driveguard/results/driveguard_config_compare/` |
| EC2 shutdown/cleanup | Operator reported stopping EC2; final instance/EBS state not rechecked here |

`segurap/driveguard-env` owns build source and documentation. The separate
`segurap/driveguard` repo owns the runner, scenarios, and comparison evidence.
The B image is owned by `snkthk`; A's existing ECR image is unchanged.

The comparison's **Autoware A** is the team's pinned reference snapshot at
`c2005594240cc60d7e143f4ddbbb5d266a8ee019`, declared by `pins.env` and
`autoware.lock.repos`: Core **1.9.0**, Universe **0.52.1**, Launch **0.52.0**.
The [official tag lookup](verification/source-versions.txt) matches these
component versions to their exact pinned commits, but finds no exact overall
release tag for A's top-level commit. **B** is the older Autoware **1.8.0**
configuration, with Core **1.8.0**, Universe **0.51.0**, Launch **0.51.0**.
Both are configurations of the same Autoware stack; B is not a newer successor.

The published image predates the later per-frame camera-timing helper changes.
The recording wrapper uploads current helper files at runtime; the current local
working tree is not asserted to be the exact source of that historical image.
Runner/recording helper changes alone do not require Autoware recompilation.
Changes to build inputs, stack patches, or system dependencies need a reviewed
new image build/tag and their own validation.

The selected comparison uses A `recorded-a-full-003` and B
`recorded-b-full-001` for baselines, and `recorded-a-lidar-001` /
`recorded-b-lidar-001` for LiDAR. All four archives were downloaded and verified.
The LiDAR comparison needs its interpretation caveat: offline bag review found
A already at 0 m/s before the fault, while B was moving at about 4.09 m/s. Keep
the recorded PASS outcomes, but do not treat the 0.02 s versus 3.55 s stop scores
as a like-for-like braking comparison. The 10-second threshold is provisional.

## 1. Provision the temporary builder

Use the EC2 launch wizard with:

| Setting | Configuration used |
| --- | --- |
| Region | US East (Ohio), `us-east-2` |
| AMI | Ubuntu Server 22.04 LTS, 64-bit x86 |
| Instance type | `m5.2xlarge`, 8 vCPUs, 32 GiB RAM |
| Storage | 250 GiB gp3; 3,000 IOPS and 125 MiB/s throughput |
| Network | Internet access and public IPv4 for SSH/downloads/upload |
| Inbound rule | TCP 22 from the administrator's current public IPv4 `/32` |
| Key pair | An existing accessible key or a newly downloaded private key |
| Volume lifecycle | Confirm Delete on termination for the disposable root disk |

Review the current instance price before launching. EC2 compute, EBS, public
IPv4, and applicable outbound transfer charges are separate. Extra gp3 IOPS and
throughput above the baseline cost extra. Allow several hours for the first
build; this is a planning allowance, not a measured successful B build time.

Wait for the instance to be Running and its status checks to pass. A default
subnet is suitable only when its routes and network controls permit the needed
internet access. No inbound VNC or application ports are needed on this builder.

## 2. Connect and verify resources

From local Windows PowerShell, substitute your own key path and public address:

```powershell
ssh -i "$HOME\Downloads\YOUR_KEY.pem" ubuntu@EC2_PUBLIC_IP
```

On first connection, compare the displayed host-key fingerprint against the
instance's EC2 system log before accepting it. Never share the private key.

Inside the EC2 Ubuntu shell:

```bash
uname -m
free -h
df -h /
command -v docker
```

The observed builder reported `x86_64`, approximately 30 GiB of RAM visible to
Linux, and 239 GB free disk. If SSH times out, verify the current server address,
instance health, and the security group's SSH source. If an existing IPv6 rule
rejects an IPv4 CIDR, add a separate IPv4 SSH rule instead of changing its family.

## 3. Install Docker on EC2

These commands run in the EC2 SSH shell, not Windows PowerShell or CloudShell.
Skip installation if a working engine and the required plugins already exist.

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl git make
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu jammy stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin

sudo docker run --rm hello-world
sudo docker buildx version
sudo docker compose version
```

The hello-world run and both plugin version checks passed in this session.
This guide consistently uses `sudo docker` and `sudo make`; registry login must
use the same Docker credential context.

## 4. Transfer and verify the reviewed source snapshot

The session used an explicit build-file archive because standalone B image
changes were still uncommitted locally. Cloning the existing remote branch
alone would not reproduce that snapshot. The archive excludes Git history,
private keys, actual credentials, results, and compiled output. Staging copies
use LF line endings. It contains 28 source files plus `manifest.json`.

Recorded provenance:

- Base environment commit: `82b95604215ca1ce4bffcb4ee063f81b590911f2`, plus local changes.
- Archive: `driveguard-b-build-20261115-045115-lidar.tar.gz`.
- Archive SHA-256: `6c9c993aa520a1c7b1eef73ac75e6949eaee6c6975dd9c9e00f9f1b935b9ed7b`.
- Manifest: per-file hashes, base revision, and LiDAR patch validation.
- The manifest's preparation-time status is historical; it is not a live build status.

This archive is a local session artifact, not a GitHub release download. For a
future build, commit/review the source changes and use the exact resulting
revision, or prepare a new reviewed archive and record its own hash. Do not reuse
the hash above for a regenerated archive.

From PowerShell in the local project root:

```powershell
scp -i "$HOME\Downloads\YOUR_KEY.pem" `
  ".\artifacts\driveguard-b-build-20261115-045115-lidar.tar.gz" `
  ubuntu@EC2_PUBLIC_IP:~/
```

In the EC2 shell, confirm the hash matches before extraction:

```bash
sha256sum ~/driveguard-b-build-20261115-045115-lidar.tar.gz
mkdir -p ~/driveguard-b-build
tar -xzf ~/driveguard-b-build-20261115-045115-lidar.tar.gz \
  -C ~/driveguard-b-build
cd ~/driveguard-b-build/driveguard-env
sudo make check
```

Use a new extraction directory for a different snapshot. `make check` validates
shell syntax and Compose configuration; it does not compile Autoware or test GPU
behavior. The transferred directory intentionally has no `.git` directory.

## 5. Build B and monitor its log

The B target selects `pins-b.env`, `autoware-b.lock.repos`, and the workspace
`/home/dev/autoware-b`. B pins the top-level Autoware commit to
`5b27e88e84683deb4afaf0aa917f80082a608871`; its components include core 1.8.0,
universe 0.51.0, and launch 0.51.0. See the lock file for the full dependency set.

The installer applies three patches: EKF diagnostics, AD API diagnostic timeouts,
and the LiDAR input remap from teammate commit `543b25b`. The LiDAR patch defaults
to the original input topic unless `DRIVEGUARD_LIDAR_INPUT` is set.

```bash
cd ~/driveguard-b-build/driveguard-env
set -o pipefail
sudo make build-vnc-b 2>&1 | tee ~/driveguard-b-build.log
```

`pipefail` prevents `tee` from hiding a failed build exit status. This builds the
local image `driveguard-dev-vnc-b:latest`; it does not publish it. The standalone
image contains only B, with `/home/dev/autoware` symlinked to B for compatibility.
The current installer uses eight parallel packages with four compiler jobs each;
its memory needs are workload-dependent. The earlier laptop attempt was killed;
memory pressure was suspected, not conclusively established.

Keep the current foreground SSH session connected. For future long builds,
consider a persistent terminal such as tmux before launching the command. Do not
start another build merely to move an already running build into tmux.

From a second SSH session, monitor without interrupting compilation:

```bash
tail -n 30 ~/driveguard-b-build.log
df -h /
```

If it fails, preserve the final error and log. Completed Docker layers can be
reused on retry; an interrupted compilation layer is not guaranteed to retain
partial compilation progress. Do not prune the build cache to recover casually.

### Recovery: `hf: command not found` during simulator setup

The first EC2 build downloaded and checksum-verified AWSIM and the Shinjuku map,
then failed while downloading CenterPoint v3.0:

```text
/home/dev/driveguard-env/scripts/install.sh: line 113: hf: command not found
```

The fix is an explicit Hugging Face CLI installation in the Dockerfile after
Autoware compilation and before `install.sh sim`. Installing it only on the EC2
host does not make it available inside a Docker build step. The installer is
downloaded successfully before it is executed; `hf --help` checks the resulting
binary. `--exclude-skill` avoids installing unrelated agent skills. The official
installer is fetched at build time rather than version-pinned, so preserve the
build logs and image digest; this does not promise bit-for-bit reproducibility.

For the already extracted session archive, transfer only the corrected Dockerfile
from PowerShell in the local project root:

```powershell
scp -i "$HOME\Downloads\YOUR_KEY.pem" `
  ".\driveguard-env\Dockerfile" `
  ubuntu@EC2_PUBLIC_IP:~/driveguard-b-build/driveguard-env/Dockerfile
```

First preserve the original EC2 Dockerfile outside the build context, then review
the difference after the transfer:

```bash
# Before transfer, on EC2:
cp ~/driveguard-b-build/driveguard-env/Dockerfile ~/Dockerfile.before-hf-fix

# After transfer, on EC2 (diff exit code 1 means differences were found):
cd ~/driveguard-b-build/driveguard-env
diff -u ~/Dockerfile.before-hf-fix Dockerfile
sha256sum Dockerfile
sudo make check
set -o pipefail
sudo make build-vnc-b 2>&1 | tee ~/driveguard-b-build-retry-hf.log
```

The earlier inputs and build instructions must remain unchanged for Docker to
reuse the compilation layer. Confirm those stages say `CACHED` during the retry;
do not use `--no-cache`. This transfer changes the extracted snapshot: retain the
original archive/manifest, the corrected Dockerfile and its SHA-256, and the retry
log together. The original archive checksum does not describe this corrected tree.

## 6. Verify the finished image

Only proceed after a successful build exit. These checks bypass the VNC
entrypoint and do not require a GPU:

```bash
sudo docker image inspect driveguard-dev-vnc-b:latest
sudo docker run --rm --entrypoint bash driveguard-dev-vnc-b:latest -c '
  set -e
  test "$AUTOWARE_DIR" = /home/dev/autoware-b
  test -f "$AUTOWARE_DIR/install/setup.bash"
  test "$(readlink -f /home/dev/autoware)" = "$AUTOWARE_DIR"
  source /home/dev/driveguard-env/pins.env
  test "$(git -C "$AUTOWARE_DIR" rev-parse HEAD)" = "$AUTOWARE_COMMIT"
  bash /home/dev/driveguard-env/scripts/install.sh verify
  source /opt/ros/humble/setup.bash
  source "$AUTOWARE_DIR/install/setup.bash"
  ros2 pkg prefix autoware_launch
'
sudo docker image history --no-trunc driveguard-dev-vnc-b:latest
```

For future builds, record the local image ID, architecture, source manifest, and verification
output. History sizes are uncompressed; they do not establish registry layer
sizes. Check GHCR's current layer and upload-time limits in the official
publishing reference. This session's B snapshot was published and pulled by
Runpod; future image versions still need their own push/pull verification. See
[GHCR publishing](publish-to-ghcr.md).

## 7. Publish and verify GHCR

Log in on EC2 with a GitHub classic token permitted to write packages under
`snkthk`. Enter it at the password prompt, never in source or a build argument:

```bash
sudo docker login ghcr.io -u snkthk
export B_IMAGE_TAG="vnc-b-snapshot-$(date -u +%Y%m%dT%H%M%SZ)"
set -o pipefail
sudo make push-vnc-b-ghcr \
  GHCR_IMAGE=ghcr.io/snkthk/driveguard-env \
  B_GHCR_TAG="$B_IMAGE_TAG" 2>&1 | tee ~/driveguard-b-push.log
sudo docker buildx imagetools inspect "ghcr.io/snkthk/driveguard-env:$B_IMAGE_TAG"
```

Pass the tag explicitly: this snapshot has no Git metadata, and a commit-only
tag would not identify its uncommitted contents. Preserve the actual tag and
registry digest printed by the tools; do not substitute an invented digest.
Docker may warn about unencrypted credential storage without a credential helper.
Use an expiring token and log out when publishing is complete.

Choose package visibility deliberately. Private images require Runpod registry
credentials with package read access; public images should be checked for
anonymous pull access. A login on the laptop does not authenticate EC2 or Runpod.

## 8. GPU validation and builder cleanup

The session's standalone B Pod ran separately from A. For a new deployment,
run the published digest on a Runpod GPU Pod. Check the display, AWSIM,
TensorRT initialization, and real B scenario behavior. The runner is installed
separately from `segurap/driveguard` and must use `--stack-config autoware-b`.
Use the same runner revision and equivalent scenario/fault/simulator/map settings
as A. Record system dependency differences across the two images. Confirm A also
has the required LiDAR patch before comparing dropout runs. Commit reviewed
results and comparison reports in `driveguard`, not this environment repo.

The actual recorded-run and comparison commands live in the separate
`driveguard` repo under `docs/driveguard_config_compare/gpu-runbook.md`,
`docs/driveguard_config_compare/recording-guide.md`, and `driveguard_config_compare/README.md`. Those guides cover
both manual Pod-terminal and Windows-wrapper routes, recording, compact exports,
download recovery, and offline analysis. Reusing this published B image does not
require rebuilding Autoware. The runner is a small separate package and may need
restoring after a Pod stop clears its container disk.

Before terminating EC2:

1. Verify the registry image and intended pull access.
2. Download the manifest, build/push logs, verification output, and image digest.
3. Log out with `sudo docker logout ghcr.io` when finished.
4. Terminate the temporary instance and confirm deletion of disposable EBS volumes.

Terminating removes local build/cache data; GHCR retains the published image.
Stopping EC2 instead retains EBS and associated storage charges. Do not remove
the only copy of evidence or a workspace that has not been preserved elsewhere.

## References

- [Docker Engine installation on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [AWS gp3 baseline performance and additional charges](https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html)
- [GHCR authentication, visibility, and limits](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)
- [General AWS environment guide](../build-on-aws.md)
