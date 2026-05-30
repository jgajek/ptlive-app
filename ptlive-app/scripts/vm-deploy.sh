#!/usr/bin/env bash
# Run on the Oracle VM after images are loaded (invoked by scripts/deploy.sh).
#
# Expects ~/ptlive-images.tar.gz from docker save on your laptop.
# HTTPS: set PTLIVE_DOMAIN (and optionally PTLIVE_ACME_EMAIL) in ptlive-app/.env on the VM.

set -euo pipefail

APP_DIR="${PTLIVE_APP_DIR:-/home/ubuntu/pt-live/ptlive-app}"
LOG="${PTLIVE_DEPLOY_LOG:-/home/ubuntu/pt-live-deploy.log}"
IMAGE_TAR="${PTLIVE_IMAGE_TAR:-/home/ubuntu/ptlive-images.tar.gz}"
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)

log() {
  echo "[$(date -Is)] $*" | tee -a "$LOG"
}

ensure_env() {
  local env_file="$APP_DIR/.env"
  if [[ -f "$env_file" ]]; then
    return
  fi

  if [[ -z "${PTLIVE_DOMAIN:-}" ]]; then
    log "ERROR: create ${env_file} first (copy deploy/.env.prod.example and set PTLIVE_DOMAIN)"
    log "Let's Encrypt requires a DNS name pointing at this VM."
    exit 1
  fi

  log "Creating ${env_file} from deploy/.env.prod.example template"
  cat >"$env_file" <<EOF
PTLIVE_DOMAIN=${PTLIVE_DOMAIN}
PTLIVE_ACME_EMAIL=${PTLIVE_ACME_EMAIL:-}
PTLIVE_API_CORS=https://${PTLIVE_DOMAIN}
MLB_SEASON=2026
TRANSACTION_LOOKBACK_DAYS=14
BOXSCORE_SEASON_START=2026-03-27
EOF
}

public_url() {
  if [[ -f "$APP_DIR/.env" ]]; then
    # shellcheck disable=SC1090
    source "$APP_DIR/.env"
  fi
  if [[ -n "${PTLIVE_DOMAIN:-}" ]]; then
    echo "https://${PTLIVE_DOMAIN}"
  else
    echo "https://unknown (set PTLIVE_DOMAIN in .env)"
  fi
}

cd "$APP_DIR"

if [[ -f "$APP_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$APP_DIR/.env"
  set +a
fi

ensure_env

if [[ ! -f "$IMAGE_TAR" ]]; then
  log "ERROR: missing ${IMAGE_TAR} — run ptlive-app/scripts/deploy.sh from your laptop"
  exit 1
fi

log "Loading Docker images from ${IMAGE_TAR}"
docker load <"$IMAGE_TAR"

log "Pulling postgres:16-alpine and caddy:2-alpine (if needed)"
"${COMPOSE[@]}" pull db caddy

log "Starting Postgres"
"${COMPOSE[@]}" up -d db

log "Running migrations (skipped rows already applied if DB came from db-push-to-vm.sh)"
if ! "${COMPOSE[@]}" run --rm migrate; then
  log "WARN: migrate failed on empty/partial DB — run ./scripts/db-push-to-vm.sh from laptop"
fi

log "Starting api + web + caddy (HTTPS on 443)"
"${COMPOSE[@]}" up -d api web caddy

rm -f "$IMAGE_TAR"
log "Removed ${IMAGE_TAR}"

"${COMPOSE[@]}" ps
log "Deploy complete — $(public_url)"
