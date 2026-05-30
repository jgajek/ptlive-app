#!/usr/bin/env bash
# Restore player_season_pp_summaries + player_rolling_pp_period from a table-only pg_dump.
#
# Expects ~/ptlive-season-pp.dump.gz (from scripts/season-pp-push-to-vm.sh).

set -euo pipefail

APP_DIR="${PTLIVE_APP_DIR:-/home/ubuntu/pt-live/ptlive-app}"
DUMP_GZ="${PTLIVE_SEASON_PP_DUMP_GZ:-/home/ubuntu/ptlive-season-pp.dump.gz}"
LOG="${PTLIVE_SEASON_PP_RESTORE_LOG:-/home/ubuntu/pt-live-season-pp-restore.log}"
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)

log() {
  echo "[$(date -Is)] $*" | tee -a "$LOG"
}

cd "$APP_DIR"

if [[ ! -f "$DUMP_GZ" ]]; then
  log "ERROR: missing ${DUMP_GZ}"
  exit 1
fi

log "Truncating player_season_pp_summaries and player_rolling_pp_period"
"${COMPOSE[@]}" exec -T db psql -U ptlive -d ptlive -v ON_ERROR_STOP=1 \
  -c "truncate public.player_season_pp_summaries, public.player_rolling_pp_period;"

log "Restoring from ${DUMP_GZ}"
gunzip -c "$DUMP_GZ" | "${COMPOSE[@]}" exec -T db pg_restore -U ptlive -d ptlive \
  --no-owner --no-acl --data-only

"${COMPOSE[@]}" exec -T db psql -U ptlive -d ptlive -c \
  "SELECT count(*) AS season_pp_rows FROM public.player_season_pp_summaries;"
"${COMPOSE[@]}" exec -T db psql -U ptlive -d ptlive -c \
  "SELECT count(*) AS rolling_pp_rows FROM public.player_rolling_pp_period;"

rm -f "$DUMP_GZ"
log "Removed ${DUMP_GZ}"
log "Season + rolling PP restore complete"
