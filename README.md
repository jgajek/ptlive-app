# pt-live

Personal PT Live stack: Docker app in [`ptlive-app/`](ptlive-app/).

## Development

See [`ptlive-app/README.md`](ptlive-app/README.md).

```bash
cd ptlive-app
make up
make sync
make sync-boxscores
```

Upload PT cards and daily CSVs via the **Sync** page (`/sync`) in the web UI.

## Deploy (Oracle VM)

Images are **built on your laptop** and loaded on the VM (1 OCPU / 1 GB — no `docker build` on the server).

```bash
cd ptlive-app
make deploy
# or: ./scripts/deploy.sh
```

Requires SSH host `ptlive` and git remote `oracle` → `ptlive:pt-live.git`.

Production serves **HTTPS on port 443** (Caddy + Let's Encrypt). Local dev stays **http://localhost:8080**.

Full details: [`ptlive-app/docs/DEPLOY-ORACLE.md`](ptlive-app/docs/DEPLOY-ORACLE.md).
