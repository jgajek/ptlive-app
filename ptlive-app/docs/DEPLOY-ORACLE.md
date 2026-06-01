# Oracle VM deploy (1 OCPU / 1 GB)

Production stack: **Postgres + API + nginx + Caddy (HTTPS)**. Sync jobs run off-peak via cron. **Never run `docker compose build` on the VM** — build on your laptop and `docker load` pre-built images.

Local dev stays **HTTP on port 8080** (`make up` with `docker-compose.yml` only).

## Prerequisites

| Where | Requirement |
|-------|-------------|
| Laptop | Docker, git, SSH to VM |
| VM | Docker, 2 GB swap, bare repo `~/pt-live.git`, work tree `~/pt-live` |
| SSH | Host alias `ptlive` in `~/.ssh/config` |
| Git | Remote `oracle` → `ptlive:pt-live.git` |
| DNS | A record for your domain → VM public IP |
| Firewall | Oracle security list: ingress **TCP 80** and **443** (close public 8080 if it was open) |

Let's Encrypt **requires a domain name** — certificates cannot be issued for a bare IP.

One-time VM setup:

```bash
# Install post-receive (checkout only; no docker build on push)
ssh ptlive 'cp ~/pt-live/deploy/post-receive ~/pt-live.git/hooks/post-receive && chmod +x ~/pt-live.git/hooks/post-receive'

# Create production .env (HTTPS + app config)
ssh ptlive
cp ~/pt-live/ptlive-app/deploy/.env.prod.example ~/pt-live/ptlive-app/.env
# Already set: ptlive.ttplabs.net / admin@ttplabs.net — edit only if those change

# Optional: install batch sync timers (America/New_York)
sudo deploy/install-batch-timers.sh
```

## HTTPS (Caddy + Let's Encrypt)

Prod compose adds a **Caddy** container that:

- Listens on **443** (HTTPS) and **80** (ACME HTTP-01 + redirect to HTTPS)
- Terminates TLS and reverse-proxies to the internal `web` nginx container
- Obtains and renews certificates automatically

The `web` container is **not** published on port 8080 in prod — only Caddy is public.

| Environment | URL | Compose |
|-------------|-----|---------|
| Local dev | `http://localhost:8080` | `docker-compose.yml` |
| Oracle VM | `https://ptlive.ttplabs.net` | `docker-compose.yml` + `docker-compose.prod.yml` |

### VM `.env` (required)

```bash
PTLIVE_DOMAIN=ptlive.ttplabs.net
PTLIVE_ACME_EMAIL=admin@ttplabs.net
PTLIVE_API_CORS=https://ptlive.ttplabs.net
```

`PTLIVE_API_CORS` must match the browser origin (the SPA is same-origin via nginx `/api` proxy, but set it correctly anyway).

Cert data persists in Docker volumes `caddy_data` / `caddy_config`.

### Cloudflare + Let's Encrypt

If `ptlive.ttplabs.net` is **proxied** (orange cloud), HTTP-01 validation hits Cloudflare first. You need either:

1. **DNS only** (grey cloud) on the `ptlive` A record → `40.233.81.230`, with Oracle ingress **TCP 80 + 443** open to the VM, or
2. **Cloudflare Origin Certificate** installed in Caddy instead of automatic LE (keep proxy on), or
3. Pause proxy briefly while Caddy obtains the first LE cert.

ACME errors like `522` / `525` in browser usually mean Cloudflare cannot reach the origin on 80/443 — fix firewall + proxy mode, then `docker compose … up -d --force-recreate caddy`.

Caddyfile env vars use `{$PTLIVE_DOMAIN}` syntax (not `{env.PTLIVE_DOMAIN}`).

## Deploy from laptop

```bash
cd ptlive-app
./scripts/deploy.sh
```

Optional first deploy without pre-created `.env`:

```bash
PTLIVE_DOMAIN=ptlive.ttplabs.net PTLIVE_ACME_EMAIL=admin@ttplabs.net ./scripts/deploy.sh
```

This script:

1. Builds `ptlive-api:prod` and `ptlive-web:prod` locally
2. Saves them to `/tmp/ptlive-images.tar.gz`
3. `git push oracle main` (VM hook checks out code only)
4. `scp` tarball to the VM
5. Runs `scripts/vm-deploy.sh` on the VM (`docker load` → migrate → `up -d api web caddy`)

Override via env: `PTLIVE_SSH_HOST`, `PTLIVE_GIT_REMOTE`, `PTLIVE_DOMAIN`, etc. (see script headers).

## Compose files

| File | Use |
|------|-----|
| `docker-compose.yml` | Local dev + image build tags |
| `docker-compose.prod.yml` | VM: Caddy HTTPS, memory limits, Postgres tuning, no published DB/API/web ports, no build |

On the VM, always use both files:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
```

## Memory limits (prod)

| Service | Limit |
|---------|-------|
| db | 256 MB |
| api | 384 MB |
| web | 64 MB |
| caddy | 64 MB |

Postgres: `shared_buffers=64MB`, `max_connections=25`, API pool `PTLIVE_PG_POOL_MAX=8`.

## Batch sync (systemd timers)

```bash
./scripts/batch-sync.sh hub        # MLB hub sync
./scripts/batch-sync.sh boxscores  # live boxscores
./scripts/batch-sync.sh season-pp  # season PP summaries (after boxscores)
./scripts/batch-sync.sh savant     # Savant leaderboards
./scripts/batch-sync.sh h2h        # H2H grid precompute (manual)
```

Jobs are serialized with `flock`. For Savant/season-pp on 1 GB RAM, timers set `PTLIVE_BATCH_STOP_APP=1` to stop api/web during the job (Caddy stays up).

Install on the VM (true **America/New_York** scheduling, DST-safe — do **not** use user crontab; VM cron ignores `CRON_TZ`):

```bash
sudo /home/ubuntu/pt-live/ptlive-app/deploy/install-batch-timers.sh
```

| Time (ET) | Job |
|-----------|-----|
| 03:30 | boxscores |
| 04:00 | season-pp (season + rolling 7g/5-app period PP) |
| 06:00 | hub |
| 06:20 | savant (staggered after hub; same flock lock) |

**Do not** run `sync-savant-daily` as an always-on container on the VM.

## Logs

| Path | Content |
|------|---------|
| `/home/ubuntu/pt-live-deploy.log` | git checkout + vm-deploy |
| `/home/ubuntu/pt-live-batch.log` | batch sync jobs (timestamps ET) |
| `docker compose … logs caddy` | TLS / ACME issues |

## Local dev (unchanged)

```bash
cd ptlive-app
make up
make sync
```

Open **http://localhost:8080** — no Caddy, no TLS, no prod compose file.

## Database transfer (recommended for first VM setup)

Your laptop Postgres already has cards, boxscores, Savant, H2H, etc. Copy it to the VM instead of re-syncing everything on 1 GB RAM:

```bash
cd ptlive-app
make db-push
# or: ./scripts/db-push-to-vm.sh
```

This:

1. `pg_dump` from local `db` container (~266 MB DB → compressed archive)
2. `scp` to the VM
3. Drops/recreates remote `ptlive` DB and `pg_restore`
4. Starts `api`, `web`, and `caddy`

Requires local `make up` (db running) and remote Postgres up (`db` service). Re-run after major local data changes.

**Typical first-time order:**

```bash
make deploy      # images + code on VM
make db-push     # full database
```

Code-only updates later: `make deploy` only (migrations run on existing data).

**Season PP precompute** (Card Database + Roster Builder season columns):

```bash
make sync-season-pp      # local only
make season-pp-push      # precompute locally + load table on VM
```

On the VM, schedule nightly refresh via `deploy/install-batch-timers.sh` (`batch-sync.sh season-pp` at 04:00 ET after boxscores).

## Troubleshooting HTTPS

1. **DNS** — `dig +short ptlive.ttplabs.net` must return the VM IP before first deploy.
2. **Firewall** — port 80 must be reachable from the internet for the initial certificate.
3. **Caddy logs** — `docker compose -f docker-compose.yml -f docker-compose.prod.yml logs caddy`
4. **Re-issue** — rare; usually fixed by correcting DNS/firewall and restarting caddy.
