#!/usr/bin/env bash
# Install PT Live batch systemd timers (true America/New_York scheduling + DST).
#
# Ubuntu's cron daemon ignores CRON_TZ in user crontabs on our VM; systemd timers
# with OnCalendar=… America/New_York are reliable.
#
# Usage (on VM):
#   sudo ./deploy/install-batch-timers.sh
#
# Removes the ubuntu user crontab if it matches deploy/cron.example (backs up first).

set -euo pipefail

APP_DIR="${PTLIVE_APP_DIR:-/home/ubuntu/pt-live/ptlive-app}"
UNIT_DIR="${APP_DIR}/deploy/systemd"
BACKUP="${HOME}/pt-live-crontab.bak.$(date -u +%Y%m%dT%H%M%SZ)"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run as root: sudo $0" >&2
  exit 1
fi

if [[ ! -d "$UNIT_DIR" ]]; then
  echo "Missing ${UNIT_DIR}" >&2
  exit 1
fi

install -m 0644 "${UNIT_DIR}/ptlive-batch-"*.service /etc/systemd/system/
install -m 0644 "${UNIT_DIR}/ptlive-batch-"*.timer /etc/systemd/system/

systemctl daemon-reload

for timer in boxscores season-pp hub savant; do
  systemctl enable "ptlive-batch-${timer}.timer"
  systemctl start "ptlive-batch-${timer}.timer"
done

if crontab -u ubuntu -l >/dev/null 2>&1; then
  crontab -u ubuntu -l >"$BACKUP"
  echo "Backed up ubuntu crontab to ${BACKUP}"
  crontab -u ubuntu -r || true
  echo "Removed ubuntu user crontab (replaced by systemd timers)."
fi

echo "Installed timers:"
systemctl list-timers 'ptlive-batch-*' --no-pager
echo
echo "Next runs (America/New_York):"
systemctl list-timers 'ptlive-batch-*' --no-pager | tail -n +2 | while read -r next _ rest; do
  echo "  ${rest}"
done
