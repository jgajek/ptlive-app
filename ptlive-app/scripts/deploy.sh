#!/usr/bin/env bash
# Build images on your laptop, push git, docker save | load on the Oracle VM.
#
# Requires: SSH host alias (default ptlive), git remote oracle → ptlive:pt-live.git
#
# Usage:
#   cd ptlive-app && ./scripts/deploy.sh
#
# Env:
#   PTLIVE_SSH_HOST      SSH config host (default: ptlive)
#   PTLIVE_GIT_REMOTE    git remote name (default: oracle)
#   PTLIVE_GIT_BRANCH    branch to push (default: main)
#   PTLIVE_REMOTE_DIR    repo path on VM (default: /home/ubuntu/pt-live)
#   PTLIVE_IMAGE_TAR     local tarball path (default: /tmp/ptlive-images.tar.gz)
#   PTLIVE_DOMAIN        passed to vm-deploy for first-time .env (optional if .env exists on VM)
#   PTLIVE_ACME_EMAIL    Let's Encrypt contact email (optional)

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
APP="$ROOT/ptlive-app"
SSH_HOST="${PTLIVE_SSH_HOST:-ptlive}"
GIT_REMOTE="${PTLIVE_GIT_REMOTE:-oracle}"
GIT_BRANCH="${PTLIVE_GIT_BRANCH:-main}"
REMOTE_DIR="${PTLIVE_REMOTE_DIR:-/home/ubuntu/pt-live}"
IMAGE_TAR="${PTLIVE_IMAGE_TAR:-/tmp/ptlive-images.tar.gz}"
API_IMAGE="ptlive-api:prod"
WEB_IMAGE="ptlive-web:prod"

export DOCKER_BUILDKIT=1

echo "==> Building ${API_IMAGE} and ${WEB_IMAGE} (laptop only; do not build on VM)"
cd "$APP"
docker compose build api web

echo "==> Saving images to ${IMAGE_TAR}"
docker save "$API_IMAGE" "$WEB_IMAGE" | gzip > "$IMAGE_TAR"
du -h "$IMAGE_TAR"

echo "==> Pushing ${GIT_BRANCH} to ${GIT_REMOTE} (checkout on VM; no docker build there)"
cd "$ROOT"
git push "$GIT_REMOTE" "$GIT_BRANCH"

echo "==> Uploading image tarball"
scp "$IMAGE_TAR" "${SSH_HOST}:ptlive-images.tar.gz"

echo "==> Running vm-deploy.sh on ${SSH_HOST}"
ssh "$SSH_HOST" \
  "PTLIVE_DOMAIN=${PTLIVE_DOMAIN:-} PTLIVE_ACME_EMAIL=${PTLIVE_ACME_EMAIL:-} bash ${REMOTE_DIR}/ptlive-app/scripts/vm-deploy.sh"

echo "==> Deploy complete"
