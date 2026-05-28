#!/bin/sh
set -e
if [ "${PTLIVE_WAIT_FOR_DB:-1}" = "1" ]; then
  echo "Waiting for Postgres…"
  python - <<'PY'
import os, sys, time
import psycopg2
url = os.environ.get("DATABASE_URL", "")
for i in range(60):
    try:
        psycopg2.connect(url).close()
        sys.exit(0)
    except psycopg2.OperationalError:
        time.sleep(1)
print("Postgres not ready", file=sys.stderr)
sys.exit(1)
PY
fi
if [ "${PTLIVE_RUN_MIGRATE:-1}" = "1" ] && [ -n "${DATABASE_URL:-}" ]; then
  echo "Applying database migrations…"
  python -m ptlive.db.apply_schema || {
    echo "Migration failed (continuing startup anyway)." >&2
  }
fi
exec "$@"
