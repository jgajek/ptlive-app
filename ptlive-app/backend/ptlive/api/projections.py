"""Odds API projections by roster slot."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel, Field

from ptlive.api import integrations
from ptlive.api import bullpens_service
from ptlive.api import probable_sp_service
from ptlive.api import projections_service
from ptlive.config import AppConfig
from ptlive.db import odds_api as odds_db
from ptlive.db import pg
from ptlive.roster.rules import ALL_SLOTS
from ptlive.roster.daily_pp import scoring_day_et

router = APIRouter(prefix="/api/projections", tags=["projections"])


class ProjectionsRefreshRequest(BaseModel):
    date_iso: str | None = Field(
        default=None,
        description=(
            "Prop slate date YYYY-MM-DD (default: scoring day with 8 AM ET rollover)."
        ),
    )
    include_alts: bool = True
    api_key: str | None = Field(
        default=None,
        description="Optional key for this fetch (otherwise stored key or ODDS_API_KEY).",
    )


def _cfg() -> AppConfig:
    from ptlive.api.app import app

    return app.state.cfg


def _last_props_updated(cfg: AppConfig) -> dict[str, Any]:
    prop_date = scoring_day_et()
    with pg.connection(cfg) as conn:
        run = odds_db.latest_odds_run(conn)
    last_updated: str | None = None
    if run and run.get("status") == "success" and run.get("finished_at"):
        last_updated = run["finished_at"]
    elif run and run.get("started_at"):
        last_updated = run["started_at"]
    return {
        "prop_date": prop_date.isoformat(),
        "last_updated": last_updated,
        "refresh_running": integrations._odds_running,
        "last_error": integrations._odds_last_error,
        "last_run_status": run.get("status") if run else None,
    }


@router.get("/meta")
def projections_meta() -> dict[str, Any]:
    return {
        "slots": list(ALL_SLOTS),
        "slot_groups": [
            {"label": "Field", "slots": ["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF"]},
            {"label": "DH / Util", "slots": ["DH", "UTIL1", "UTIL2"]},
            {"label": "Starters", "slots": ["SP1", "SP2"]},
            {"label": "Relief", "slots": ["RP1", "RP2"]},
        ],
    }


@router.get("/status")
def projections_status() -> dict[str, Any]:
    cfg = _cfg()
    out = _last_props_updated(cfg)
    day = scoring_day_et()
    with pg.connection(cfg) as conn:
        summary = odds_db.props_summary_for_date(conn, day)
        game_lines = odds_db.game_lines_summary_for_date(conn, day)
    out["props_summary"] = summary
    out["game_lines_summary"] = game_lines
    return out


@router.get("/bullpens")
def bullpens(
    date_iso: str | None = Query(default=None, alias="date"),
    season: int | None = None,
) -> dict[str, Any]:
    """Today's slate teams with standings, probable SP matchup, and relievers."""
    cfg = _cfg()
    from datetime import date as date_type

    game_date = date_type.fromisoformat(date_iso) if date_iso else None
    try:
        return bullpens_service.list_bullpens(
            cfg,
            game_date=game_date,
            season=season,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/probable-sp")
def probable_starters(
    date_iso: str | None = Query(default=None, alias="date"),
    season: int | None = None,
) -> dict[str, Any]:
    """Today's probable SPs with season pitching rates and last five starts."""
    cfg = _cfg()
    from datetime import date as date_type

    game_date = date_type.fromisoformat(date_iso) if date_iso else None
    try:
        return probable_sp_service.list_probable_starters(
            cfg,
            game_date=game_date,
            season=season,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def projections_for_slot(
    slot: str = Query(..., description="Roster slot code (C, 1B, SP1, …)"),
    include_partial: bool = Query(
        default=False,
        description="Include players missing required Odds API markets.",
    ),
    date_iso: str | None = Query(default=None, alias="date"),
    season: int | None = None,
) -> dict[str, Any]:
    if slot not in ALL_SLOTS:
        raise HTTPException(status_code=400, detail=f"Unknown slot: {slot}")
    cfg = _cfg()
    from datetime import date as date_type

    prop_date = date_type.fromisoformat(date_iso) if date_iso else None
    try:
        return projections_service.list_slot_projections(
            cfg,
            slot=slot,
            include_partial=include_partial,
            prop_date=prop_date,
            season=season,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/refresh")
def refresh_projections(
    background_tasks: BackgroundTasks,
    body: ProjectionsRefreshRequest | None = None,
) -> dict[str, Any]:
    if not integrations._odds_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Odds API fetch already in progress")

    req = body or ProjectionsRefreshRequest()
    integrations._odds_running = True
    api_key = (req.api_key or "").strip() or None
    background_tasks.add_task(
        integrations._run_odds_background,
        date_iso=req.date_iso,
        include_alts=req.include_alts,
        api_key=api_key,
    )
    meta = _last_props_updated(_cfg())
    return {
        "status": "started",
        "date_iso": req.date_iso,
        "message": "Refreshing Odds API props in background.",
        **meta,
    }
