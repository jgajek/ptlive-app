#!/usr/bin/env bash
# Serialized batch jobs for the Oracle VM (systemd timers or manual). Uses flock
# so jobs never overlap.
#
# Usage (on VM, from ptlive-app/):
#   ./scripts/batch-sync.sh hub
#   ./scripts/batch-sync.sh boxscores
#   ./scripts/batch-sync.sh season-pp
#   ./scripts/batch-sync.sh savant
#   ./scripts/batch-sync.sh h2h
#
# Scheduled runs: deploy/install-batch-timers.sh (America/New_York, DST-safe).
#
# Env:
#   PTLIVE_BATCH_STOP_APP=1   stop api/web before season-pp, savant, or h2h (frees RAM)

set -euo pipefail

APP_DIR="${PTLIVE_APP_DIR:-/home/ubuntu/pt-live/ptlive-app}"
LOCK="${PTLIVE_BATCH_LOCK:-/tmp/ptlive-batch.lock}"
LOG="${PTLIVE_BATCH_LOG:-/home/ubuntu/pt-live-batch.log}"
LOG_TZ="${PTLIVE_BATCH_LOG_TZ:-America/New_York}"
JOB="${1:-}"
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)

log() {
  echo "[$(TZ="$LOG_TZ" date -Is)] $*" | tee -a "$LOG"
}

usage() {
  echo "Usage: $0 {hub|boxscores|season-pp|savant|h2h}" >&2
  exit 2
}

[[ -n "$JOB" ]] || usage

cd "$APP_DIR"

if [[ -f "$APP_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$APP_DIR/.env"
  set +a
fi

exec 9>"$LOCK"
if ! flock -n 9; then
  log "SKIP ${JOB}: another batch job holds ${LOCK}"
  exit 0
fi

stop_app() {
  if [[ "${PTLIVE_BATCH_STOP_APP:-0}" == "1" ]]; then
    log "Stopping api + web to free memory"
    "${COMPOSE[@]}" stop api web || true
  fi
}

start_app() {
  if [[ "${PTLIVE_BATCH_STOP_APP:-0}" == "1" ]]; then
    log "Starting api + web"
    "${COMPOSE[@]}" up -d api web
  fi
}

log "START ${JOB}"
case "$JOB" in
  hub)
    "${COMPOSE[@]}" --profile sync run --rm sync --full
    ;;
  boxscores)
    "${COMPOSE[@]}" --profile sync run --rm sync --boxscores-live
    ;;
  season-pp)
    stop_app
    docker compose -f docker-compose.yml run --rm --no-deps api python -m ptlive.season_pp.precompute
    start_app
    ;;
  savant)
    stop_app
    "${COMPOSE[@]}" --profile sync run --rm sync-savant
    start_app
    ;;
  h2h)
    stop_app
    # Do NOT add docker-compose.prod.yml here: prod caps api at 384M and H2H needs ~400MB+.
    # OOM after delete would wipe h2h_matchup_percentiles for the season.
    docker compose -f docker-compose.yml run --rm --no-deps api python -m ptlive.h2h.precompute
    start_app
    ;;
  *)
    usage
    ;;
esac
log "DONE ${JOB}"
