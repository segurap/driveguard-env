# Build and run DriveGuard on AWS

This guide builds the DriveGuard image on an AWS EC2 GPU instance and runs the
Runpod-compatible VNC service from this repository. The AWS instance is the
Linux/NVIDIA runtime; your laptop is only the SSH/VNC client.

There are two independent workflows:

### Workflow A: build and publish the image

This workflow produces a Docker image and uploads it to ECR. It requires a
native Linux/AMD64 Docker builder, disk, RAM, and network access, but does not
require an NVIDIA GPU. The builder can be a CPU-only Linux server. Use:

```bash
make check
make build-vnc
make push-vnc-ecr AWS_REGION=us-east-2 AWS_ACCOUNT_ID=123456789012
```

The image is not executed as part of the Docker build. GPU-dependent behavior
is validated later on a GPU runtime host.

### Workflow B: run an image

This workflow starts an already-built image, either from ECR or from the local
Docker cache. It requires an x86-64 Linux host with an NVIDIA GPU, a working
NVIDIA driver, the NVIDIA Container Toolkit, and sufficient GPU memory.

For an image already pushed to private ECR:

```bash
aws ecr get-login-password --region us-east-2 \
  | docker login --username AWS --password-stdin \
    123456789012.dkr.ecr.us-east-2.amazonaws.com
docker pull 123456789012.dkr.ecr.us-east-2.amazonaws.com/driveguard-env:vnc-latest
```

The current Compose file uses `driveguard-dev-vnc:latest` as its local image
name. Retag the pulled ECR image locally, then start it without rebuilding:

```bash
docker tag \
  123456789012.dkr.ecr.us-east-2.amazonaws.com/driveguard-env:vnc-latest \
  driveguard-dev-vnc:latest
VNC_PASSWORD='choose8ch' make run-vnc
```

For a locally built image, skip the ECR login and pull steps:

```bash
make build-vnc
VNC_PASSWORD='choose8ch' make run-vnc
```

The remainder of this guide describes the GPU runtime workflow. If the image
was built on a separate CPU-only machine, begin at the GPU validation and
runtime setup steps on the EC2 GPU instance, then pull the image from ECR.

## 1. Create the EC2 instance

Use an x86-64 EC2 instance with an NVIDIA GPU and an Ubuntu 22.04 or 24.04
operating system. An AWS Deep Learning AMI or another AMI with a working
NVIDIA driver is the easiest starting point.

Choose a GPU with at least 8 GB of VRAM. AWSIM plus Autoware use approximately
6.8 GB in the reference setup, so additional VRAM is recommended for headroom.

Allocate at least:

- 16 GB system RAM.
- 100 GB of EBS storage for the source tree, Docker layers, build artifacts,
  models, and TensorRT engines.
- An EBS volume with enough free space for the first Autoware build; the build
  can peak around 9 GB of RAM and the image/build cache is large.

### CPU instance cost estimates

The following are approximate Linux On-Demand prices for `us-east-1`, checked
in October 2026. The monthly figure uses 730 running hours. AWS bills EC2
Linux instances per second with a one-minute minimum, so a short-lived build
normally costs much less than the monthly equivalent. Prices vary by region,
operating system, tenancy, and purchase model; verify the final estimate in
the [AWS Pricing Calculator](https://calculator.aws/).

| Instance | vCPU | RAM | Approx. USD/hour | Approx. USD/month at 730h | Use for this project |
| --- | ---: | ---: | ---: | ---: | --- |
| `c6i.2xlarge` | 8 | 16 GiB | `$0.3400` | `$248.20` | Minimum practical build size |
| `c6i.4xlarge` | 16 | 32 GiB | `$0.6800` | `$496.40` | Current launcher baseline |
| `c7i.2xlarge` | 8 | 16 GiB | `$0.3570` | `$260.61` | Newer minimum option |
| `c7i.4xlarge` | 16 | 32 GiB | `$0.7140` | `$521.22` | Recommended build option |
| `c7a.4xlarge` | 16 | 32 GiB | `$0.8211` | `$599.40` | AMD compute-optimized option |
| `m7a.2xlarge` | 8 | 32 GiB | `$0.5187` | `$378.65` | More RAM, fewer CPUs |
| `m7a.4xlarge` | 16 | 64 GiB | `$1.0374` | `$757.30` | Comfortable memory headroom |
| `r7i.xlarge` | 4 | 32 GiB | `$0.2646` | `$193.16` | Memory-rich but CPU-light |
| `r7i.2xlarge` | 8 | 64 GiB | `$0.5292` | `$386.32` | Memory-rich alternative |

The automated EC2 launcher selects the first available type in this order:

```text
c7a.4xlarge → c7i.4xlarge → c6i.4xlarge
```

This makes `c7a.4xlarge` the default while retaining practical Intel
fallbacks. The selection checks whether each type is offered in the requested
AWS Region. It does not guarantee that the selected type has immediate
capacity in the specific Availability Zone associated with the subnet; an
EC2 capacity error may still require another subnet or a manual
`INSTANCE_TYPE` override.

To force a specific type:

```bash
export INSTANCE_TYPE=c7i.4xlarge
make launch-aws-builder REPO_BRANCH=runpod-vnc-ecr
```

These estimates exclude:

- The encrypted gp3 EBS volume and its provisioned storage/IOPS/throughput.
- EBS snapshots.
- Public IPv4 addresses, if used.
- Data transfer, NAT gateways, VPC endpoints, and CloudWatch/SSM charges.
- AWS taxes and any applicable credits.
- Spot, Savings Plans, Reserved Instances, or Capacity Reservation pricing.

For a temporary builder, terminate the instance immediately after confirming
the image is in ECR. The hourly instance charge stops, but EBS and other
resources continue to incur charges until they are removed.

For networking, allow SSH only from your administrator IP. Do not expose VNC
port 5901 to the public internet unless there is a specific reason and an
additional access-control layer. The recommended workflow uses an SSH tunnel.

## 2. Connect and check the GPU

Connect to the instance using the `ubuntu` user for a standard Ubuntu AMI, or
the AMI-specific user if the selected AMI documents a different one:

```bash
ssh -i /path/to/key.pem ubuntu@EC2_PUBLIC_IP
```

Verify that the NVIDIA driver is installed and working:

```bash
nvidia-smi
nvidia-smi -L
uname -m
```

The expected architecture is `x86_64`. If `nvidia-smi` fails, fix the EC2
driver/AMI before continuing. Docker cannot install or repair the host NVIDIA
driver.

## 3. Install Docker and the NVIDIA Container Toolkit

Install Docker Engine and the Compose plugin using the official Docker
installation instructions for the Ubuntu release on the instance:

- Docker Engine: <https://docs.docker.com/engine/install/ubuntu/>
- NVIDIA Container Toolkit: <https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html>

After installing the toolkit, register the NVIDIA runtime and restart Docker:

```bash
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

Allow the login user to run Docker without `sudo`, then start a new shell:

```bash
sudo usermod -aG docker "$USER"
exit
```

Reconnect over SSH and verify both Docker and GPU-container integration:

```bash
docker info
docker compose version
docker run --rm --gpus all nvidia/cuda:12.8.0-base-ubuntu22.04 nvidia-smi
```

If the CUDA test cannot see the GPU, stop here and repair the NVIDIA runtime
configuration before building DriveGuard.

## 4. Get the code

Clone the repository on the EC2 instance. Keep the repository on local EBS,
not an ephemeral mount:

```bash
git clone <DRIVEGUARD_REPOSITORY_URL> driveguard-env
cd driveguard-env
```

The `src/` directory is bind-mounted into the container, so create it before
the first run if it is not already present:

```bash
mkdir -p src
```

## 5. Build the images

The build must run on a native Linux/AMD64 Docker engine. The first build
compiles Autoware and can take approximately two hours. Docker reuses the
completed stages if a later stage fails.

Validate the repository first:

```bash
make check
make check-vnc
```

Build the standard image if you need the host-X11 variant:

```bash
make build
```

Build the AWS/VNC image used for a headless EC2 instance:

```bash
make build-vnc
```

Build both images if the instance will support both workflows:

```bash
make build-all
```

The build downloads the pinned Autoware repositories, AWSIM, the Shinjuku
map, and the CenterPoint v3.0 model bundle. Do not delete the Docker build
cache while the build is in progress.

## 6. Start the VNC service

The VNC image starts an NVIDIA-backed headless Xorg display and exports that
same display through `x11vnc`. This is important because AWSIM uses Vulkan and
RViz needs GPU-backed OpenGL.

Start the service with a short VNC password. Classic VNC authentication stores
only eight characters:

```bash
VNC_PASSWORD='choose8ch' make run-vnc
```

Check the container, GPU, health state, and VNC listener:

```bash
docker ps
docker inspect -f '{{.State.Health.Status}}' driveguard-dev-vnc
docker exec driveguard-dev-vnc nvidia-smi
docker exec driveguard-dev-vnc bash -lc 'xdpyinfo -display "${DISPLAY:-:0}" | head'
docker exec driveguard-dev-vnc bash -lc 'ss -ltn | grep :5901'
```

The first health check can remain `starting` while Xorg initializes. If it
becomes `unhealthy`, inspect the logs:

```bash
docker logs driveguard-dev-vnc
docker exec driveguard-dev-vnc tail -100 /home/dev/.vnc/Xorg0.log
docker exec driveguard-dev-vnc tail -100 /home/dev/.vnc/x11vnc.log
```

## 7. Connect securely from your laptop

Use an SSH tunnel instead of opening port 5901 to the internet. Run this on
your laptop and leave it running:

```bash
ssh -i /path/to/key.pem \
  -N \
  -L 5901:127.0.0.1:5901 \
  ubuntu@EC2_PUBLIC_IP
```

Then connect your VNC client to:

```text
127.0.0.1:5901
```

Enter the `VNC_PASSWORD` used to start the container. On macOS, the built-in
client can be opened with:

```bash
open 'vnc://127.0.0.1:5901'
```

If your SSH user is not `ubuntu`, replace it in the tunnel command. The VNC
port does not need to be added to the EC2 security group when using this
tunnel.

## 8. Start AWSIM and Autoware

Open a shell in the running container:

```bash
docker exec -it driveguard-dev-vnc bash
```

The VNC entrypoint has already configured the display and ROS environment.
Use two shells or two VNC terminals:

Terminal 1 — start AWSIM:

```bash
autoware_LTerm1
```

Wait for the Shinjuku scene to load and for AWSIM to publish sensor data.

Terminal 2 — start Autoware:

```bash
autoware_LTerm2
```

`autoware_LTerm2` waits for the AWSIM process and the
`/sensing/lidar/top/pointcloud_raw` topic before launching Autoware. The first
Autoware launch on a new GPU may build TensorRT engines and take several
minutes. Those engines persist in the `autoware_data` Docker volume.

RViz can be started manually from a container shell or VNC terminal:

```bash
rviz2
```

For a fully automatic GUI startup, use the optional flags when starting the
service:

```bash
VNC_PASSWORD='choose8ch' \
VNC_START_APPS=1 \
VNC_START_AWSIM=1 \
make run-vnc
```

Even in this mode, start Autoware only after AWSIM has loaded its scene and is
publishing topics.

## 9. Stop, restart, and update

Stop the VNC container while keeping the image and persistent model volume:

```bash
docker compose --profile vnc down
```

Restart it after a host reboot or GPU-runtime change:

```bash
VNC_PASSWORD='choose8ch' make run-vnc
```

If the container reports an NVML error after a host-side Docker or systemd
change, restart the container:

```bash
docker restart driveguard-dev-vnc
```

Pull code changes and rebuild only the affected image:

```bash
git pull --ff-only
make check
make build-vnc
VNC_PASSWORD='choose8ch' make run-vnc
```

Do not remove the `autoware_data` volume unless you intentionally want to
redownload models and rebuild TensorRT engines:

```bash
docker volume ls | grep autoware_data
```

## 10. Common AWS-specific failures

### `nvidia-smi` fails on the host

The EC2 AMI does not have a working NVIDIA driver, the instance is not a GPU
instance, or the driver is incompatible with the selected kernel. Repair the
host driver before touching Docker.

### `docker run --gpus all ... nvidia-smi` fails

The NVIDIA Container Toolkit is not registered with Docker, or Docker was not
restarted after installation:

```bash
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

### VNC connects but the desktop is black or AWSIM is slow

Inspect the Xorg and x11vnc logs. The container must have a GPU-backed Xorg
display; a Mesa-only VNC display is not sufficient for AWSIM/RViz.

### Autoware cannot see AWSIM topics

Confirm that AWSIM is running in the same container and that the scene is
loaded. Then check:

```bash
ros2 topic list | grep -E '^/(clock|sensing/lidar/top/pointcloud_raw)$'
```

The image configures CycloneDDS for loopback discovery and a participant range
up to 99. If you run outside the container or change the networking mode, also
check loopback multicast and the kernel receive-buffer settings.

### The build runs out of disk

Check Docker and EBS space:

```bash
df -h
docker system df
```

Expand the EBS volume and filesystem, or move Docker’s data root to a larger
volume. Avoid pruning active build layers during the initial build.

## 11. Publish the VNC image to Amazon ECR

There are two supported destinations:

- The existing public ECR repository used by the project:
  `public.ecr.aws/n7n3k6p6/driveguard-env`.
- A private ECR repository in your AWS account, recommended when the image is
  only for your own EC2 instances or AWS services.

### Option A: push to private ECR

Install and configure the AWS CLI on the EC2 instance or another trusted Linux
builder. The identity needs permission to authenticate to ECR, create or use
the repository, and push image layers. Confirm the identity and region first:

```bash
aws configure
aws sts get-caller-identity
export AWS_REGION=us-east-2
export AWS_ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
export ECR_REPOSITORY=driveguard-env
```

The repository can be created explicitly:

```bash
aws ecr describe-repositories \
  --repository-names "$ECR_REPOSITORY" \
  --region "$AWS_REGION" >/dev/null 2>&1 || \
aws ecr create-repository \
  --repository-name "$ECR_REPOSITORY" \
  --region "$AWS_REGION"
```

Log Docker in to the regional private ECR registry:

```bash
ECR_REGISTRY="$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"
aws ecr get-login-password --region "$AWS_REGION" \
  | docker login --username AWS --password-stdin "$ECR_REGISTRY"
```

Build and push the VNC image using the repository helper:

```bash
AWS_REGION="$AWS_REGION" \
AWS_ACCOUNT_ID="$AWS_ACCOUNT_ID" \
ECR_REPOSITORY="$ECR_REPOSITORY" \
make push-vnc-ecr
```

The helper builds `driveguard-dev-vnc:latest`, logs in to ECR, creates the
repository if it does not exist, tags the image as
`<account>.dkr.ecr.<region>.amazonaws.com/<repository>:vnc-latest`, and pushes
it.

For a reproducible deployment, also publish an immutable tag. The image can
be tagged and pushed without rebuilding:

```bash
IMAGE="$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$ECR_REPOSITORY"
docker tag driveguard-dev-vnc:latest "$IMAGE:vnc-$(git rev-parse --short HEAD)"
docker push "$IMAGE:vnc-$(git rev-parse --short HEAD)"
```

Verify the remote image:

```bash
aws ecr describe-images \
  --repository-name "$ECR_REPOSITORY" \
  --region "$AWS_REGION" \
  --query 'imageDetails[].imageTags' \
  --output table
```

To use the private image on another EC2 host, that host needs an IAM role or
user permission for `ecr:GetAuthorizationToken` and the image pull actions.
Log in there with the same `aws ecr get-login-password` command, then pull:

```bash
docker pull "$IMAGE:vnc-latest"
```

### Option B: push to the project’s public ECR repository

The repository’s existing public destination is configured as
`ECR_VNC_IMAGE` in the Makefile. Public ECR requires its own public registry
authentication flow and appropriate repository permissions. After obtaining
the public ECR credentials, push an explicitly tagged image:

```bash
make build-vnc
make push-vnc PUSH_IMAGE=public.ecr.aws/n7n3k6p6/driveguard-env:vnc-latest
```

The generic `push-vnc` target only tags and pushes; it does not perform an ECR
login. Authenticate to the target registry first and verify that the local
Docker account has push permission.

Do not put AWS access keys, ECR tokens, or image-pull secrets in this
repository, `.env`, a Dockerfile, or a committed Runpod template. Prefer an
EC2 instance role, AWS IAM Identity Center, or another short-lived credential
mechanism.

## 12. Launch an EC2 builder with secret injection

The repository includes
[`scripts/aws/launch-build-instance.sh`](../scripts/aws/launch-build-instance.sh).
It launches one EC2 instance, bootstraps Docker and the AWS CLI, retrieves a
Git token from `../github_access_token.env`, clones the repository, runs
`make check` and `make build-vnc`, and pushes the image to the existing public
ECR repository by default.

For this short-lived builder workflow, the Git token is placed in EC2
user-data, written to `/run/driveguard-git-token`, used through `GIT_ASKPASS`,
and deleted after cloning. User-data is accessible to the instance during
bootstrap, so use this only for a temporary builder and terminate the
instance after the push. AWS secret keys are not injected; the instance
profile is still needed for ECR authentication.

### One-time IAM and secret setup

Keep the existing token file one directory above the repository:

```text
../github_access_token.env
```

The Makefile reads it automatically when launching the builder. No separate
token preparation command is needed. The EC2 instance profile needs ECR
permissions to obtain an authorization token and push image layers. SSM
permissions are only needed if you want to use Session Manager.

The instance must also have network access to SSM, ECR, GitHub, and Ubuntu
package repositories. Private subnets need suitable NAT or VPC endpoints.

### Launch the builder

The launcher is configured through environment variables. `AMI_ID` can point to
a CPU-only Ubuntu AMI because GPU access is not needed to build or push the
image. Use a GPU AMI and a GPU `INSTANCE_TYPE` only if the same instance will
also run AWSIM/Autoware after the build.

The supplied parent configuration uses `auto` for the infrastructure values:

- `AMI_ID=auto` resolves the current Ubuntu 22.04 AMD64 AMI through
  Canonical's public `ebs-gp2` SSM parameter. The launched root volume is
  provisioned separately as gp3.
- `SUBNET_ID=auto` selects the first available default-VPC subnet.
- `SECURITY_GROUP_ID=auto` selects the default security group for that VPC.

This removes the need to look up those three IDs manually. It assumes the
account has a default VPC with a subnet that can reach the internet or the
required VPC endpoints. Keep `INSTANCE_PROFILE` explicit because it determines
the EC2 builder's permissions.

Use the AWS CLI browser login for the local launcher. This creates temporary
credentials and avoids the expired static credentials in the old
`../runpod.env` file. First clear credential environment variables because
environment variables take precedence over AWS profiles:

```bash
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
make aws-login
make aws-whoami
```

The Makefile defaults to `AWS_PROFILE=driveguard`, so no separate
`export AWS_PROFILE=driveguard` command is required. To use another profile for
one invocation, override it explicitly:

```bash
AWS_PROFILE=another-profile make aws-whoami
AWS_PROFILE=another-profile make launch-aws-builder REPO_BRANCH=runpod-vnc-ecr
```

`aws login` requires AWS CLI 2.32.0 or newer and opens a browser for AWS
Management Console authentication. Your installed CLI supports it. AWS then
caches temporary credentials for the selected profile and refreshes them
during the session. See the [AWS CLI login documentation](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html).

If your organization specifically uses IAM Identity Center/SSO instead of
console login, configure that profile once:

```bash
aws configure sso --profile driveguard
aws sso login --profile driveguard
export AWS_PROFILE=driveguard
aws sts get-caller-identity
```

```bash
set -a
source ../driveguard-builder.env
set +a

export AWS_REGION=us-east-2
# The parent file defaults these three values to auto.
export AMI_ID=auto
export SUBNET_ID=auto
export SECURITY_GROUP_ID=auto
export REPO_URL=https://github.com/ORG/driveguard-env.git
export ROOT_VOLUME_GB=150
export ECR_REPOSITORY=driveguard-env
export ECR_PUSH=1

# Optional; public is the default.
export ECR_DESTINATION=public
export PUBLIC_ECR_ALIAS=n7n3k6p6

make launch-aws-builder REPO_BRANCH=runpod-vnc-ecr
```

`REPO_BRANCH` defaults to `main`. Pass it on the Make command line to build
another branch. At present, the repository's `main` branch lacks this build
Makefile, so use `REPO_BRANCH=runpod-vnc-ecr` until the changes are merged.
Only changes pushed to GitHub are included in the EC2 clone.

The builder Make target uses the active AWS profile for EC2 and Public ECR
operations. The EC2 instance uses `INSTANCE_PROFILE` for its ECR access; no
local AWS secret keys are copied to the instance.

If `INSTANCE_TYPE` is omitted, the launcher selects `c7a.4xlarge`, then
`c7i.4xlarge`, then `c6i.4xlarge` based on regional offerings.

The default destination is:

```text
public.ecr.aws/n7n3k6p6/driveguard-env:vnc-latest
```

The launcher authenticates to Public ECR in `us-east-1` (Public ECR's required
authentication region), tags the local image
with that name, and pushes it. Pushing `vnc-latest` again replaces the tag's
current image reference; this is the normal overwrite operation and does not
require deleting the repository.

To use private ECR instead:

```bash
export ECR_DESTINATION=private
make launch-aws-builder REPO_BRANCH=runpod-vnc-ecr
```

Private mode uses the account and region from the launcher and pushes to the
private repository named by `ECR_REPOSITORY`.

### Overwrite versus delete

The normal update operation is a push to the same tag:

```bash
make push-vnc-public
```

This updates `vnc-latest`. Existing image layers may remain in the registry as
untagged images until an ECR lifecycle policy or cleanup operation removes
them. That is safer than deleting the repository and preserves the public
repository URL.

Deleting the entire public repository is intentionally not part of the
launcher. It is destructive, may remove access for consumers, and is not
needed to publish a replacement image. If repository deletion is explicitly
required, perform it as a separate, reviewed AWS CLI operation with the
appropriate Public ECR permissions.

The instance profile name is an IAM instance-profile name, not just the IAM
role name. If the profile is not named the same as the role, set
`INSTANCE_PROFILE` to the profile and attach the permissions to its role.

The script prints the instance ID and an SSM connection command. Monitor the
bootstrap process with:

```bash
INSTANCE_ID=i-xxxxxxxxxxxxxxxxx
aws ssm start-session --target "$INSTANCE_ID" --region "$AWS_REGION"
sudo tail -f /var/log/driveguard-bootstrap.log
```

The build is complete when this marker exists:

```bash
sudo test -f /var/lib/driveguard-build-complete
```

After confirming the image is in ECR, terminate the builder if it is no longer
needed. EBS volumes marked for deletion are removed with the instance, but
ECR images remain available:

```bash
aws ec2 terminate-instances \
  --instance-ids "$INSTANCE_ID" \
  --region "$AWS_REGION"
```

The launcher is intentionally non-destructive with respect to ECR and does
not terminate the instance automatically, so the build logs can be inspected
before cleanup.
