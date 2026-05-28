# PT Live App

Standalone, Docker-first PT Live hub: **Postgres**, **FastAPI**, **React** UI, and MLB sync jobs. No dependency on the parent monorepo at runtime — only third-party packages and code vendored under `backend/ptlive/`.

## Quick start

```bash
cd ptlive-app
cp .env.example .env   # optional port overrides
make up              # db + migrate + api + web
make sync            # teams, rosters, transactions (needs network)
make sync-boxscores  # recent game lines for roster stats
```

Open **http://localhost:8080** (nginx → API → Postgres).

First-time data load:

```bash
make seed    # up + sync + boxscores-live
```

## Services

| Service | Port | Role |
|---------|------|------|
| `web` | 8080 | React SPA (nginx proxies `/api`) |
| `api` | 8000 | Standings + team detail |
| `db` | 5432 | Postgres 16 (`ptlive` / `ptlive`) |
| `sync` | — | One-shot MLB sync (`--profile sync`) |
| `sync-savant` | — | Baseball Savant player Statcast leaderboards (`--profile sync`) |
| `sync-savant-daily` | — | Loop Savant sync every 24h (`--profile sync-daily`) |

Use the **Sync** page (`/sync`) for hub sync status and manual Baseball Savant fetches. **Player card standard stats** come from the MLB Stats API via Hub sync; **Statcast** comes from Baseball Savant.

For a full inventory of feeds, app dependencies, sync cadence, and how to check freshness, see **[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)**.

## Common commands

```bash
make up / down / down-v / build / logs / ps
make migrate
make sync
make sync-boxscores
make sync-season          # long backfill
make sync-savant          # Baseball Savant player Statcast leaderboards
make sync-savant-daily    # optional nightly Savant fetch (86400s interval)
```

```bash
docker compose --profile sync run --rm sync --date 2026-05-19 --boxscores
make shell-db             # psql
```

## Layout

```
ptlive-app/
  docker-compose.yml
  Makefile
  db/migrations/          # Postgres schema
  backend/
    Dockerfile
    ptlive/               # Python package (api, sync, mlb_api, db)
  frontend/               # Vite + React
```

## Development without Docker

**Postgres** must match `DATABASE_URL`. From `ptlive-app/`:

```bash
export DATABASE_URL=postgresql://ptlive:ptlive@localhost:5432/ptlive
export PTLIVE_APP_ROOT=$(pwd)
pip install -r backend/requirements.txt
PYTHONPATH=backend python -m ptlive.db.apply_schema
PYTHONPATH=backend python -m ptlive.api
cd frontend && npm install && npm run dev
```

## Source control

This directory is intended to be **self-contained** for git (own repo or subtree). Upload PT cards and daily CSVs via the Sync page (`/sync`).

## Hosting later

Build images from this tree, point `DATABASE_URL` at managed Postgres, run `migrate` once per deploy, and schedule `sync` / `sync-boxscores` via cron or a worker service.

**Oracle Always Free VM (1 GB RAM):** see **[docs/DEPLOY-ORACLE.md](docs/DEPLOY-ORACLE.md)** — build on laptop, `docker load` on VM, prod compose overrides, cron batch sync.
