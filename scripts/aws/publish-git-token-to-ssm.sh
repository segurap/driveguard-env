#!/usr/bin/env bash
# Copy an existing local GitHub token into encrypted SSM Parameter Store.
# The token is read locally and is never printed or committed.
set -euo pipefail

CONFIG_FILE="${BUILDER_ENV:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/driveguard-builder.env}"
TOKEN_FILE="${GITHUB_TOKEN_FILE:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/github_access_token.env}"

[ -f "$CONFIG_FILE" ] || { echo "Builder config not found: $CONFIG_FILE" >&2; exit 2; }
[ -f "$TOKEN_FILE" ] || { echo "Git token file not found: $TOKEN_FILE" >&2; exit 2; }

set -a
# shellcheck disable=SC1090
source "$CONFIG_FILE"
# shellcheck disable=SC1090
source "$TOKEN_FILE"
set +a

[ -n "${AWS_REGION:-}" ] || { echo "AWS_REGION is required in $CONFIG_FILE" >&2; exit 2; }
[ -n "${GIT_TOKEN_SSM_PARAMETER:-}" ] || { echo "GIT_TOKEN_SSM_PARAMETER is required in $CONFIG_FILE" >&2; exit 2; }
[ -n "${GITHUB_TOKEN:-}" ] || { echo "GITHUB_TOKEN is empty in $TOKEN_FILE" >&2; exit 2; }
command -v aws >/dev/null || { echo "aws CLI is required" >&2; exit 2; }

aws ssm put-parameter \
    --name "$GIT_TOKEN_SSM_PARAMETER" \
    --type SecureString \
    --value "$GITHUB_TOKEN" \
    --overwrite \
    --region "$AWS_REGION" \
    --query 'Version' \
    --output text >/dev/null

unset GITHUB_TOKEN
echo "Stored Git token in SSM parameter $GIT_TOKEN_SSM_PARAMETER in $AWS_REGION."
