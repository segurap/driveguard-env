#!/usr/bin/env bash
# Launch an EC2 instance that clones DriveGuard, builds the VNC image, and
# optionally pushes it to ECR. The GitHub token is injected into user-data for
# bootstrap, used through GIT_ASKPASS, and removed after the clone completes.
set -euo pipefail

required() {
    local name="$1"
    [ -n "${!name:-}" ] || missing+=("$name")
}

missing=()
required AWS_REGION
required AMI_ID
required SUBNET_ID
required SECURITY_GROUP_ID
required REPO_URL
required GITHUB_TOKEN

if [ "${#missing[@]}" -gt 0 ]; then
    echo "Missing required builder settings:" >&2
    printf '  %s\n' "${missing[@]}" >&2
    echo "Fill them in ../driveguard-builder.env or override them in the environment." >&2
    exit 2
fi

ECR_PUSH="${ECR_PUSH:-1}"
if [ "$ECR_PUSH" = "1" ] && [ -z "${INSTANCE_PROFILE:-}" ]; then
    echo "INSTANCE_PROFILE is required when ECR_PUSH=1." >&2
    echo "Set an EC2 instance-profile name with ECR push permissions, or set ECR_PUSH=0 to build only." >&2
    exit 2
fi

INSTANCE_TYPE_OVERRIDE="${INSTANCE_TYPE:-}"
INSTANCE_TYPE_CANDIDATES=(c7a.4xlarge c7i.4xlarge c6i.4xlarge)
ROOT_VOLUME_GB="${ROOT_VOLUME_GB:-150}"
KEY_NAME="${KEY_NAME:-}"
REPO_BRANCH="${REPO_BRANCH:-main}"
ECR_REPOSITORY="${ECR_REPOSITORY:-driveguard-env}"
ECR_DESTINATION="${ECR_DESTINATION:-public}"
PUBLIC_ECR_ALIAS="${PUBLIC_ECR_ALIAS:-n7n3k6p6}"
INSTANCE_NAME="${INSTANCE_NAME:-driveguard-image-builder}"

command -v aws >/dev/null || { echo "aws CLI is required" >&2; exit 2; }

# Make selects an AWS profile for the local launcher. An explicit --profile
# keeps stale credential environment variables from overriding that login.
aws_cli() {
    if [ -n "${AWS_PROFILE:-}" ]; then
        aws --profile "$AWS_PROFILE" "$@"
    else
        aws "$@"
    fi
}

ACCOUNT_ID="$(aws_cli sts get-caller-identity --query Account --output text)"

if [ "$AMI_ID" = auto ]; then
    AMI_ID="$(aws_cli ssm get-parameter \
        --name /aws/service/canonical/ubuntu/server/22.04/stable/current/amd64/hvm/ebs-gp2/ami-id \
        --region "$AWS_REGION" \
        --query 'Parameter.Value' \
        --output text)"
fi

if [ "$SUBNET_ID" = auto ] || [ "$SECURITY_GROUP_ID" = auto ]; then
    DEFAULT_VPC_ID="$(aws_cli ec2 describe-vpcs \
        --region "$AWS_REGION" \
        --filters Name=isDefault,Values=true Name=state,Values=available \
        --query 'Vpcs[0].VpcId' \
        --output text)"
    [ -n "$DEFAULT_VPC_ID" ] && [ "$DEFAULT_VPC_ID" != None ] || {
        echo "No default VPC found in $AWS_REGION; set SUBNET_ID and SECURITY_GROUP_ID explicitly." >&2
        exit 1
    }
fi

if [ "$SUBNET_ID" = auto ]; then
    SUBNET_ID="$(aws_cli ec2 describe-subnets \
        --region "$AWS_REGION" \
        --filters Name=vpc-id,Values="$DEFAULT_VPC_ID" Name=state,Values=available Name=default-for-az,Values=true \
        --query 'Subnets[0].SubnetId' \
        --output text)"
    [ -n "$SUBNET_ID" ] && [ "$SUBNET_ID" != None ] || {
        echo "No default subnet found in $AWS_REGION; set SUBNET_ID explicitly." >&2
        exit 1
    }
fi

if [ "$SECURITY_GROUP_ID" = auto ]; then
    SECURITY_GROUP_ID="$(aws_cli ec2 describe-security-groups \
        --region "$AWS_REGION" \
        --filters Name=vpc-id,Values="$DEFAULT_VPC_ID" Name=group-name,Values=default \
        --query 'SecurityGroups[0].GroupId' \
        --output text)"
    [ -n "$SECURITY_GROUP_ID" ] && [ "$SECURITY_GROUP_ID" != None ] || {
        echo "No default security group found in $AWS_REGION; set SECURITY_GROUP_ID explicitly." >&2
        exit 1
    }
fi

if [ -n "$INSTANCE_TYPE_OVERRIDE" ]; then
    INSTANCE_TYPE="$INSTANCE_TYPE_OVERRIDE"
else
    OFFERINGS="$(aws_cli ec2 describe-instance-type-offerings \
        --region "$AWS_REGION" \
        --location-type region \
        --filters "Name=instance-type,Values=$(IFS=,; echo "${INSTANCE_TYPE_CANDIDATES[*]}")" \
        --query 'InstanceTypeOfferings[].InstanceType' \
        --output text)"
    INSTANCE_TYPE=""
    for candidate in "${INSTANCE_TYPE_CANDIDATES[@]}"; do
        if printf '%s\n' "$OFFERINGS" | tr '\t' '\n' | grep -Fxq "$candidate"; then
            INSTANCE_TYPE="$candidate"
            break
        fi
    done
    [ -n "$INSTANCE_TYPE" ] || {
        echo "None of the preferred instance types is offered in $AWS_REGION:" >&2
        printf '  %s\n' "${INSTANCE_TYPE_CANDIDATES[@]}" >&2
        exit 1
    }
fi

# Quote values into the user-data script. The Git token is injected only for
# this launch, written to /run on the instance, and removed after cloning.
quote() { printf '%q' "$1"; }
USER_DATA_FILE="$(mktemp)"
trap 'rm -f "$USER_DATA_FILE"' EXIT

cat >"$USER_DATA_FILE" <<EOF
#!/usr/bin/env bash
set -Eeuo pipefail
exec > >(tee -a /var/log/driveguard-bootstrap.log | logger -t driveguard-bootstrap -s 2>/dev/console) 2>&1

export DEBIAN_FRONTEND=noninteractive
REGION=$(quote "$AWS_REGION")
REPO_URL=$(quote "$REPO_URL")
REPO_BRANCH=$(quote "$REPO_BRANCH")
GITHUB_TOKEN=$(quote "$GITHUB_TOKEN")
ECR_REPOSITORY=$(quote "$ECR_REPOSITORY")
ECR_PUSH=$(quote "$ECR_PUSH")
ECR_DESTINATION=$(quote "$ECR_DESTINATION")
PUBLIC_ECR_ALIAS=$(quote "$PUBLIC_ECR_ALIAS")
AWS_ACCOUNT_ID=$(quote "$ACCOUNT_ID")

apt-get update
apt-get install -y --no-install-recommends ca-certificates curl git jq awscli docker.io docker-compose-v2 make
systemctl enable --now docker

BUILD_USER="ubuntu"
id "\$BUILD_USER" >/dev/null 2>&1 || BUILD_USER="ec2-user"
install -d -o "\$BUILD_USER" -g "\$BUILD_USER" /home/\$BUILD_USER/driveguard-build
cd /home/\$BUILD_USER/driveguard-build

TOKEN_FILE="/run/driveguard-git-token"
umask 077
printf '%s\\n' "\$GITHUB_TOKEN" >"\$TOKEN_FILE"
unset GITHUB_TOKEN

# GIT_ASKPASS avoids putting the token in the clone URL or process arguments.
ASKPASS="/run/driveguard-git-askpass"
cat >"\$ASKPASS" <<'ASKPASS_EOF'
#!/usr/bin/env bash
case "\$1" in
  *Username*) printf '%s\\n' 'x-access-token' ;;
  *Password*) cat /run/driveguard-git-token ;;
esac
ASKPASS_EOF
chmod 700 "\$ASKPASS"
export GIT_ASKPASS="\$ASKPASS"
export GIT_TERMINAL_PROMPT=0

git clone --branch "\$REPO_BRANCH" --depth 1 "\$REPO_URL" source
cd source
rm -f "\$TOKEN_FILE" "\$ASKPASS"
unset GIT_ASKPASS GIT_TERMINAL_PROMPT

make check
make build-vnc

if [ "\$ECR_PUSH" = "1" ]; then
    if [ "\$ECR_DESTINATION" = "public" ]; then
        make push-vnc-public-existing \
            AWS_PROFILE= \
            ECR_REPOSITORY="\$ECR_REPOSITORY" \
            PUBLIC_ECR_ALIAS="\$PUBLIC_ECR_ALIAS"
    elif [ "\$ECR_DESTINATION" = "private" ]; then
        make push-vnc-ecr \
            AWS_PROFILE= \
            AWS_REGION="\$REGION" \
            AWS_ACCOUNT_ID="\$AWS_ACCOUNT_ID" \
            ECR_REPOSITORY="\$ECR_REPOSITORY"
    else
        echo "ECR_DESTINATION must be public or private" >&2
        exit 2
    fi
fi

touch /var/lib/driveguard-build-complete
echo "DriveGuard build completed successfully."
EOF

ARGS=(
    ec2 run-instances
    --region "$AWS_REGION"
    --image-id "$AMI_ID"
    --instance-type "$INSTANCE_TYPE"
    --count 1
    --subnet-id "$SUBNET_ID"
    --security-group-ids "$SECURITY_GROUP_ID"
    --block-device-mappings "DeviceName=/dev/sda1,Ebs={VolumeSize=$ROOT_VOLUME_GB,VolumeType=gp3,DeleteOnTermination=true,Encrypted=true}"
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$INSTANCE_NAME},{Key=Project,Value=DriveGuard},{Key=Purpose,Value=image-build}]"
    --user-data "file://$USER_DATA_FILE"
)
[ -n "${INSTANCE_PROFILE:-}" ] && ARGS+=(--iam-instance-profile "Name=$INSTANCE_PROFILE")
[ -n "$KEY_NAME" ] && ARGS+=(--key-name "$KEY_NAME")

INSTANCE_ID="$(aws_cli "${ARGS[@]}" --query 'Instances[0].InstanceId' --output text)"
echo "Launched $INSTANCE_ID"
echo "Region: $AWS_REGION"
echo "Instance type: $INSTANCE_TYPE"
echo "Build log: /var/log/driveguard-bootstrap.log"
echo "Completion marker: /var/lib/driveguard-build-complete"
echo
echo "Wait for the instance, then connect with SSM or SSH."
echo "SSM: aws ssm start-session --target $INSTANCE_ID --region $AWS_REGION"
