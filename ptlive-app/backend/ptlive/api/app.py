"""FastAPI app: standings (MLB API) + team detail (Postgres + MLB team stats)."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from ptlive.api import cache_version, db_queries, mlb_services
from ptlive.api.integrations import router as sync_router
from ptlive.api.leaderboard import router as leaderboard_router
from ptlive.api.player_cards import router as player_cards_router
from ptlive.api.projections import router as projections_router
from ptlive.api.h2h import router as h2h_router
from ptlive.api.roster_builder import router as roster_builder_router
from ptlive.api.divisions import division_label
from ptlive.db import pg
from ptlive.config import AppConfig, load_dotenv


def _cors_origins() -> list[str]:
    raw = os.environ.get("PTLIVE_API_CORS", "http://localhost:5173,http://127.0.0.1:5173")
    return [o.strip() for o in raw.split(",") if o.strip()]


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv()
    app.state.cfg = AppConfig.from_env()
    yield


app = FastAPI(title="PT Live API", version="0.1.0", lifespan=lifespan)
app.include_router(sync_router)
app.include_router(leaderboard_router)
app.include_router(player_cards_router)
app.include_router(projections_router)
app.include_router(roster_builder_router)
app.include_router(h2h_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/cache/version")
def cache_version_get() -> dict[str, Any]:
    cfg: AppConfig = app.state.cfg
    return cache_version.build_cache_versions(cfg)


@app.get("/api/standings")
def standings(season: int | None = None) -> dict[str, Any]:
    cfg: AppConfig = app.state.cfg
    season = season or cfg.mlb_season
    with pg.connection(cfg) as conn:
        teams_by_id = db_queries.fetch_teams_by_id(conn)
    if not teams_by_id:
        teams_by_id = mlb_services.fetch_mlb_teams_by_id(season)
    return mlb_services.fetch_standings(season, teams_by_id)


@app.get("/api/teams/{mlb_team_id}")
def team_detail(mlb_team_id: int) -> dict[str, Any]:
    cfg: AppConfig = app.state.cfg
    detail = db_queries.load_team_detail(cfg, mlb_team_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Team not found")
    team = detail["team"]
    team["division_name"] = division_label(team.get("division_id"))
    season = team["season"]
    detail["mlb_stats"] = mlb_services.fetch_team_mlb_stats(mlb_team_id, season)
    detail["stat_ranks"] = mlb_services.fetch_team_stat_ranks(mlb_team_id, season)
    detail["rank_total"] = 30
    with pg.connection(cfg) as conn:
        teams_by_id = db_queries.fetch_teams_by_id(conn)
        if not teams_by_id:
            teams_by_id = mlb_services.fetch_mlb_teams_by_id(season)
        from ptlive.api.team_run_profile import (
            build_team_run_profile,
            build_team_standings_snapshot,
        )

        detail["run_profile"] = build_team_run_profile(
            conn,
            mlb_team_id=mlb_team_id,
            season=season,
            teams_by_id=teams_by_id,
            mlb_stats=detail["mlb_stats"],
            stat_ranks=detail["stat_ranks"],
        )
        detail["standings"] = build_team_standings_snapshot(
            teams_by_id, season, mlb_team_id
        )
    return detail
