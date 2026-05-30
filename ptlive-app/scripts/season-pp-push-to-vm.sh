#!/usr/bin/env bash
# Run season PP precompute locally, dump the table, and restore on the Oracle VM.
#
# Usage:
#   cd ptlive-app && ./scripts/season-pp-push-to-vm.sh
#
# Requires: local db container running (make up), migration applied, SSH host ptlive.
#
# Env:
#   PTLIVE_SSH_HOST          SSH host (default: ptlive)
#   PTLIVE_REMOTE_DIR        repo on VM (default: /home/ubuntu/pt-live)
#   PTLIVE_SEASON_PP_DUMP_GZ local dump path (default: /tmp/ptlive-season-pp.dump.gz)

set -euo pipefail

APP="$(cd "$(dirname "$0")/.." && pwd)"
SSH_HOST="${PTLIVE_SSH_HOST:-ptlive}"
REMOTE_DIR="${PTLIVE_REMOTE_DIR:-/home/ubuntu/pt-live}"
DUMP_GZ="${PTLIVE_SEASON_PP_DUMP_GZ:-/tmp/ptlive-season-pp.dump.gz}"
REMOTE_DUMP="${PTLIVE_REMOTE_SEASON_PP_DUMP_GZ:-/home/ubuntu/ptlive-season-pp.dump.gz}"

cd "$APP"

if ! docker compose ps --status running db --format '{{.Name}}' 2>/dev/null | grep -q .; then
  echo "ERROR: local db container is not running. Run: make up" >&2
  exit 1
fi

echo "==> Building api image (migrations + precompute code)"
docker compose build api

echo "==> Applying migrations (local)"
docker compose run --rm migrate

echo "==> Precomputing season PP summaries (local)"
docker compose run --rm --no-deps api python -m ptlive.season_pp.precompute

echo "==> Dumping player_season_pp_summaries"
docker compose exec -T db pg_dump -U ptlive -Fc --no-owner --no-acl \
  -t public.player_season_pp_summaries ptlive | gzip >"$DUMP_GZ"
du -h "$DUMP_GZ"
docker compose exec -T db psql -U ptlive -d ptlive -c \
  "SELECT count(*) AS season_pp_rows FROM public.player_season_pp_summaries;"

echo "==> Ensuring Postgres is up on ${SSH_HOST}"
ssh "$SSH_HOST" "cd ${REMOTE_DIR}/ptlive-app && set -a && source .env 2>/dev/null; set +a && docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d db"

echo "==> Uploading season PP dump and helper scripts"
scp "$DUMP_GZ" "${SSH_HOST}:${REMOTE_DUMP}"
scp "$APP/scripts/season-pp-restore-on-vm.sh" "${SSH_HOST}:${REMOTE_DIR}/ptlive-app/scripts/"
scp "$APP/db/migrations/20260609000000_player_season_pp_summaries.sql" \
  "${SSH_HOST}:/tmp/ptlive-season-pp-migration.sql"

echo "==> Ensuring migration + restore on VM"
ssh "$SSH_HOST" bash -s <<REMOTE
set -euo pipefail
APP_DIR="${REMOTE_DIR}/ptlive-app"
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)
cd "\$APP_DIR"
chmod +x scripts/season-pp-restore-on-vm.sh
"\${COMPOSE[@]}" exec -T db psql -U ptlive -d ptlive -v ON_ERROR_STOP=1 \
  < /tmp/ptlive-season-pp-migration.sql
"\${COMPOSE[@]}" exec -T db psql -U ptlive -d ptlive -v ON_ERROR_STOP=1 -c \
  "insert into public.schema_migrations (filename) values ('20260609000000_player_season_pp_summaries.sql') on conflict do nothing;"
bash scripts/season-pp-restore-on-vm.sh
REMOTE

echo "==> Done — season PP summaries loaded on remote Postgres"
