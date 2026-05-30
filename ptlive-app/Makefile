.PHONY: up down build logs migrate sync sync-boxscores sync-season sync-savant sync-h2h sync-season-pp sync-savant-daily seed shell-db ps deploy db-push season-pp-push

COMPOSE := docker compose
SYNC := $(COMPOSE) --profile sync run --rm sync
SYNC_SAVANT := $(COMPOSE) --profile sync run --rm sync-savant

up: build
	$(COMPOSE) up -d
	@echo "PT Live: http://localhost:$${PTLIVE_WEB_PORT:-8080}"

down:
	$(COMPOSE) down

down-v: ## Remove containers and Postgres volume
	$(COMPOSE) down -v

build:
	$(COMPOSE) build
	$(COMPOSE) --profile sync build sync sync-savant

logs:
	$(COMPOSE) logs -f

migrate:
	$(COMPOSE) run --rm migrate

sync: ## Teams, rosters, transactions
	$(SYNC) --full

sync-boxscores: ## Yesterday + today boxscores
	$(SYNC) --boxscores-live

sync-season: ## Full season boxscore backfill (slow)
	$(SYNC) --boxscores-season

sync-savant: ## Baseball Savant player Statcast leaderboards (+ H2H matchup grid)
	$(SYNC_SAVANT)

sync-h2h: ## Rebuild H2H matchup percentile grid (requires Savant data)
	$(COMPOSE) build api
	$(COMPOSE) run --rm api python -m ptlive.h2h.precompute

sync-season-pp: ## Precompute season + rolling period PP from player_game_lines
	$(COMPOSE) run --rm api python -m ptlive.season_pp.precompute

sync-savant-daily: ## Background loop: Savant sync every 24h (compose profile sync-daily)
	$(COMPOSE) --profile sync-daily up -d sync-savant-daily

seed: up sync sync-boxscores ## Start stack + initial MLB data
	@echo "Seed complete. Open http://localhost:$${PTLIVE_WEB_PORT:-8080}"

shell-db:
	$(COMPOSE) exec db psql -U ptlive -d ptlive

ps:
	$(COMPOSE) ps

deploy: ## Build on laptop, push git + docker load on Oracle VM
	bash scripts/deploy.sh

db-push: ## Dump local Postgres and restore on Oracle VM
	bash scripts/db-push-to-vm.sh

season-pp-push: ## Precompute season PP locally and load into VM Postgres
	bash scripts/season-pp-push-to-vm.sh
