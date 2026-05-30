#!/usr/bin/env bash
# Restore a pg_dump archive into the VM Postgres (run on Oracle VM).
#
# Expects ~/ptlive-db.dump.gz (from scripts/db-push-to-vm.sh on your laptop).
#
# Usage:
#   bash scripts/db-restore-on-vm.sh

set -euo pipefail

APP_DIR="${PTLIVE_APP_DIR:-/home/ubuntu/pt-live/ptlive-app}"
DUMP_GZ="${PTLIVE_DB_DUMP_GZ:-/home/ubuntu/ptlive-db.dump.gz}"
LOG="${PTLIVE_DB_RESTORE_LOG:-/home/ubuntu/pt-live-db-restore.log}"
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)

log() {
  echo "[$(date -Is)] $*" | tee -a "$LOG"
}

cd "$APP_DIR"

if [[ -f "$APP_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$APP_DIR/.env"
  set +a
fi

if [[ ! -f "$DUMP_GZ" ]]; then
  log "ERROR: missing ${DUMP_GZ}"
  exit 1
fi

log "Stopping app containers (keep Postgres running)"
"${COMPOSE[@]}" stop api web caddy 2>/dev/null || true

log "Terminating connections to ptlive database"
"${COMPOSE[@]}" exec -T db psql -U ptlive -d postgres -v ON_ERROR_STOP=1 <<'SQL'
SELECT pg_terminate_backend(pid)
FROM pg_stat_activity
WHERE datname = 'ptlive' AND pid <> pg_backend_pid();
SQL

log "Recreating empty ptlive database"
"${COMPOSE[@]}" exec -T db psql -U ptlive -d postgres -v ON_ERROR_STOP=1 <<'SQL'
DROP DATABASE IF EXISTS ptlive;
CREATE DATABASE ptlive OWNER ptlive;
SQL

log "Restoring from ${DUMP_GZ} (this may take a few minutes)"
gunzip -c "$DUMP_GZ" | "${COMPOSE[@]}" exec -T db pg_restore -U ptlive -d ptlive --no-owner --no-acl

log "Starting api + web + caddy"
"${COMPOSE[@]}" up -d api web caddy

rm -f "$DUMP_GZ"
log "Removed ${DUMP_GZ}"

"${COMPOSE[@]}" ps
log "Restore complete — https://${PTLIVE_DOMAIN:-ptlive.ttplabs.net}"
