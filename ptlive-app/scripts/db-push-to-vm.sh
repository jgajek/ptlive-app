#!/usr/bin/env bash
# Dump local Postgres and restore on the Oracle VM (full DB transfer).
#
# Use this for first-time VM setup instead of re-running all sync jobs on 1 GB RAM.
# Requires local stack db container running (make up).
#
# Usage:
#   cd ptlive-app && ./scripts/db-push-to-vm.sh
#
# Env:
#   PTLIVE_SSH_HOST       SSH host (default: ptlive)
#   PTLIVE_REMOTE_DIR     repo on VM (default: /home/ubuntu/pt-live)
#   PTLIVE_DB_DUMP_GZ     local dump path (default: /tmp/ptlive-db.dump.gz)

set -euo pipefail

APP="$(cd "$(dirname "$0")/.." && pwd)"
SSH_HOST="${PTLIVE_SSH_HOST:-ptlive}"
REMOTE_DIR="${PTLIVE_REMOTE_DIR:-/home/ubuntu/pt-live}"
DUMP_GZ="${PTLIVE_DB_DUMP_GZ:-/tmp/ptlive-db.dump.gz}"
REMOTE_DUMP="${PTLIVE_REMOTE_DB_DUMP_GZ:-/home/ubuntu/ptlive-db.dump.gz}"

cd "$APP"

if ! docker compose ps --status running db --format '{{.Name}}' 2>/dev/null | grep -q .; then
  echo "ERROR: local db container is not running. Run: make up" >&2
  exit 1
fi

echo "==> Dumping local ptlive database"
docker compose exec -T db pg_dump -U ptlive -Fc --no-owner --no-acl ptlive | gzip >"$DUMP_GZ"
du -h "$DUMP_GZ"
docker compose exec -T db psql -U ptlive -d ptlive -c \
  "SELECT count(*) AS migrations FROM schema_migrations;"

echo "==> Ensuring Postgres is up on ${SSH_HOST}"
ssh "$SSH_HOST" "cd ${REMOTE_DIR}/ptlive-app && set -a && source .env 2>/dev/null; set +a && docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d db"

echo "==> Uploading dump"
scp "$DUMP_GZ" "${SSH_HOST}:${REMOTE_DUMP}"

echo "==> Restoring on VM"
ssh "$SSH_HOST" "bash ${REMOTE_DIR}/ptlive-app/scripts/db-restore-on-vm.sh"

echo "==> Done — https://ptlive.ttplabs.net (after DNS/TLS propagate)"
