#!/usr/bin/env bash
# Run PP precompute locally, dump summary tables, and restore on the Oracle VM.
#
# Usage:
#   cd ptlive-app && ./scripts/season-pp-push-to-vm.sh
#
# Requires: local db container running (make up), migrations applied, SSH host ptlive.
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

MIGRATIONS=(
  "20260609000000_player_season_pp_summaries.sql"
  "20260610000000_player_rolling_pp_period.sql"
)

cd "$APP"

if ! docker compose ps --status running db --format '{{.Name}}' 2>/dev/null | grep -q .; then
  echo "ERROR: local db container is not running. Run: make up" >&2
  exit 1
fi

echo "==> Building api image (migrations + precompute code)"
docker compose build api

echo "==> Applying migrations (local)"
docker compose run --rm migrate

echo "==> Precomputing season + rolling period PP (local)"
docker compose run --rm --no-deps api python -m ptlive.season_pp.precompute

echo "==> Dumping player_season_pp_summaries + player_rolling_pp_period"
docker compose exec -T db pg_dump -U ptlive -Fc --no-owner --no-acl \
  -t public.player_season_pp_summaries \
  -t public.player_rolling_pp_period \
  ptlive | gzip >"$DUMP_GZ"
du -h "$DUMP_GZ"
docker compose exec -T db psql -U ptlive -d ptlive -c \
  "SELECT count(*) AS season_pp_rows FROM public.player_season_pp_summaries;"
docker compose exec -T db psql -U ptlive -d ptlive -c \
  "SELECT count(*) AS rolling_pp_rows FROM public.player_rolling_pp_period;"

echo "==> Ensuring Postgres is up on ${SSH_HOST}"
ssh "$SSH_HOST" "cd ${REMOTE_DIR}/ptlive-app && set -a && source .env 2>/dev/null; set +a && docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d db"

echo "==> Uploading PP dump and helper scripts"
scp "$DUMP_GZ" "${SSH_HOST}:${REMOTE_DUMP}"
scp "$APP/scripts/season-pp-restore-on-vm.sh" "${SSH_HOST}:${REMOTE_DIR}/ptlive-app/scripts/"
for mig in "${MIGRATIONS[@]}"; do
  scp "$APP/db/migrations/${mig}" "${SSH_HOST}:/tmp/ptlive-${mig}"
done

echo "==> Ensuring migrations + restore on VM"
ssh "$SSH_HOST" bash -s <<REMOTE
set -euo pipefail
APP_DIR="${REMOTE_DIR}/ptlive-app"
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)
cd "\$APP_DIR"
chmod +x scripts/season-pp-restore-on-vm.sh
for mig in ${MIGRATIONS[*]}; do
  "\${COMPOSE[@]}" exec -T db psql -U ptlive -d ptlive -v ON_ERROR_STOP=1 \
    < "/tmp/ptlive-\${mig}"
  "\${COMPOSE[@]}" exec -T db psql -U ptlive -d ptlive -v ON_ERROR_STOP=1 -c \
    "insert into public.schema_migrations (filename) values ('\${mig}') on conflict do nothing;"
done
bash scripts/season-pp-restore-on-vm.sh
REMOTE

echo "==> Done — season + rolling PP summaries loaded on remote Postgres"
