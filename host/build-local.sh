#!/usr/bin/env bash
# Build only: no simulator or host settings are changed by this command.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
mkdir -p artifacts/phase1
stamp=$(date -u +%Y%m%dT%H%M%SZ)
log="artifacts/phase1/local-build-$stamp.log"
status="artifacts/phase1/local-build-$stamp.exit"
trap 'printf "%s\n" "$?" > "$status"' EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
echo "Building pinned stack with local concurrency; log: $log"
docker compose -f docker-compose.yml -f docker-compose.local.yml config --quiet
docker compose --progress plain -f docker-compose.yml -f docker-compose.local.yml build 2>&1 | tee "$log"
echo 'Build complete. Runtime graphics and baseline qualification are separate steps.'
