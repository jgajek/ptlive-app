"""PT Live roster builder API."""

from __future__ import annotations

import threading
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ptlive.api import roster_builder_db
from ptlive.config import AppConfig
from ptlive.roster.rules import (
    ALL_SLOTS,
    CAP_DIAMOND,
    CAP_GOLD,
    CAP_PERFECT,
    OHTANI_BREF_IDS,
    eligible_for_slot,
    pp_for_slot,
    roster_valid,
    tier_violations,
)

router = APIRouter(prefix="/api/roster/builder", tags=["roster-builder"])

_box_refresh_lock = threading.Lock()
_box_refresh_running = False
_box_refresh_error: str | None = None
_box_refresh_last: dict[str, Any] | None = None


class DailyPpRequest(BaseModel):
    slot: str
    date: str | None = Field(
        default=None,
        description="Calendar day (YYYY-MM-DD) in US/Eastern; default today.",
    )
    assignments: dict[str, int] | None = Field(
        default=None,
        description="Current roster slot → card_id for roster daily PP total.",
    )


class RosterDailyPpRequest(BaseModel):
    date: str | None = None
    assignments: dict[str, int] = Field(default_factory=dict)


class SaveRosterRequest(BaseModel):
    slate_date: str = Field(description="Slate date (YYYY-MM-DD) to associate with this lineup.")
    assignments: dict[str, int] = Field(
        description="Roster slot → card_id; all slots required for a valid save.",
    )


class OptimizeRosterRequest(BaseModel):
    projection_source: str = Field(
        description="Projection source: batx, rotowire, or odds.",
    )
    rp_max_rating: int | None = Field(
        default=79,
        ge=1,
        le=120,
        description="RP slots limited to this card rating or below (silver default).",
    )


def _meta() -> dict[str, Any]:
    return {
        "slots": list(ALL_SLOTS),
        "tier_caps": {
            "perfect": CAP_PERFECT,
            "diamond": CAP_DIAMOND,
            "gold": CAP_GOLD,
        },
        "field_slots": ["C", "1B", "2B", "3B", "SS", "LF", "CF", "RF"],
        "util_slots": ["DH", "UTIL1", "UTIL2"],
        "sp_slots": ["SP1", "SP2"],
        "rp_slots": ["RP1", "RP2"],
        "ohtani_bref_ids": sorted(OHTANI_BREF_IDS),
        "two_way_note": (
            "Two-way players may fill DH, UTIL1, UTIL2, SP1, or SP2 but only one roster slot."
        ),
    }


@router.get("/meta")
def builder_meta() -> dict[str, Any]:
    return _meta()


@router.get("")
def builder_data(
    season: int | None = None,
    days: int = Query(default=7, ge=1, le=30),
    slot: str | None = None,
) -> dict[str, Any]:
    """
    Card pool with injury status and rolling PP.

    Optional ``slot`` adds ``pp_for_slot`` on each card for that roster position.
    """
    from ptlive.api.app import app

    cfg: AppConfig = app.state.cfg
    season = season or cfg.mlb_season
    payload = roster_builder_db.load_builder_payload(cfg, season=season, days=days)
    payload["meta"] = _meta()

    if slot:
        slot = slot.strip().upper()
        if slot not in ALL_SLOTS:
            raise HTTPException(status_code=400, detail=f"Unknown slot: {slot}")
        payload = roster_builder_db.builder_payload_for_slot(
            payload, cfg=cfg, season=season, slot=slot
        )
    return payload


@router.get("/daily-pp")
def daily_pp_get(
    slot: str,
    date_iso: str | None = Query(default=None, alias="date"),
    assignments: str | None = None,
) -> dict[str, Any]:
    """Daily PP breakdown for all cards eligible for ``slot`` (includes live games)."""
    from ptlive.api.app import app

    slot = slot.strip().upper()
    if slot not in ALL_SLOTS:
        raise HTTPException(status_code=400, detail=f"Unknown slot: {slot}")

    assign_map: dict[str, int] | None = None
    if assignments:
        assign_map = {}
        for part in assignments.split(","):
            part = part.strip()
            if ":" not in part:
                continue
            s, cid = part.split(":", 1)
            s = s.strip().upper()
            try:
                assign_map[s] = int(cid.strip())
            except ValueError:
                continue

    game_date = date.fromisoformat(date_iso) if date_iso else None
    cfg: AppConfig = app.state.cfg
    return roster_builder_db.load_daily_pp_payload(
        cfg, slot=slot, game_date=game_date, assignments=assign_map
    )


@router.post("/daily-pp")
def daily_pp_post(body: DailyPpRequest) -> dict[str, Any]:
    from ptlive.api.app import app

    slot = body.slot.strip().upper()
    if slot not in ALL_SLOTS:
        raise HTTPException(status_code=400, detail=f"Unknown slot: {slot}")
    game_date = date.fromisoformat(body.date) if body.date else None
    cfg: AppConfig = app.state.cfg
    return roster_builder_db.load_daily_pp_payload(
        cfg, slot=slot, game_date=game_date, assignments=body.assignments
    )


def _latest_boxscore_sync_at(cfg: AppConfig) -> str | None:
    from ptlive.db import pg

    with pg.connection(cfg) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                select finished_at
                from public.sync_runs
                where sync_kind in ('boxscores', 'boxscores-live')
                  and status = 'success'
                  and finished_at is not null
                order by finished_at desc
                limit 1
                """
            )
            row = cur.fetchone()
    if not row or row[0] is None:
        return None
    ts = row[0]
    return ts.isoformat() if hasattr(ts, "isoformat") else str(ts)


def _run_box_refresh() -> None:
    global _box_refresh_running, _box_refresh_error, _box_refresh_last
    from ptlive.api.app import app

    cfg: AppConfig = app.state.cfg
    try:
        from ptlive.api.mlb_sync_jobs import run_mlb_job

        # Scoring day through calendar today ET (prior slate until 8 AM rollover).
        code = run_mlb_job("boxscores_live", force_boxscores=True)
        _box_refresh_last = {
            "exit_code": code,
            "finished_at": _latest_boxscore_sync_at(cfg) if code == 0 else None,
        }
        _box_refresh_error = None if code == 0 else f"Sync exited with code {code}"
    except Exception as exc:
        _box_refresh_error = str(exc)
        _box_refresh_last = {"exit_code": 1}
    finally:
        _box_refresh_running = False
        _box_refresh_lock.release()


@router.get("/card-pp-detail")
def card_pp_detail(
    card_id: int = Query(..., ge=1),
    slot: str | None = Query(
        default=None,
        description="Roster or leaderboard slot (C, SP, RP, …). Omit for top-overall rules.",
    ),
    date_iso: str | None = Query(default=None, alias="date"),
    game_pk: int | None = Query(
        default=None,
        ge=1,
        description="When set, breakdown is for this game only (player card timeline).",
    ),
) -> dict[str, Any]:
    """Daily PP breakdown for one card (leaderboard PP tooltips)."""
    from ptlive.api.app import app

    game_date = date.fromisoformat(date_iso) if date_iso else None
    cfg: AppConfig = app.state.cfg
    payload = roster_builder_db.load_card_pp_detail(
        cfg,
        card_id=card_id,
        slot=slot,
        game_date=game_date,
        game_pk=game_pk,
    )
    if not payload:
        raise HTTPException(status_code=404, detail="Card not found or no MLB mapping")
    return payload


@router.post("/roster-daily-pp")
def roster_daily_pp_total(body: RosterDailyPpRequest) -> dict[str, Any]:
    """Sum of today's PP for the current roster (per-slot scoring rules)."""
    from ptlive.api.app import app

    game_date = date.fromisoformat(body.date) if body.date else None
    cfg: AppConfig = app.state.cfg
    return roster_builder_db.load_roster_daily_pp_total(
        cfg, assignments=body.assignments, game_date=game_date
    )


@router.post("/refresh-boxscores")
def refresh_boxscores() -> dict[str, Any]:
    """Re-fetch today's boxscores (includes in-progress games)."""
    global _box_refresh_running, _box_refresh_error
    if not _box_refresh_lock.acquire(blocking=False):
        return {
            "status": "running",
            "message": "Boxscore refresh already in progress.",
        }
    _box_refresh_running = True
    _box_refresh_error = None
    thread = threading.Thread(target=_run_box_refresh, daemon=True)
    thread.start()
    return {"status": "started", "message": "Refreshing today's boxscores…"}


@router.get("/refresh-boxscores/status")
def refresh_boxscores_status() -> dict[str, Any]:
    from ptlive.api.app import app

    cfg: AppConfig = app.state.cfg
    last_updated = _latest_boxscore_sync_at(cfg)
    return {
        "running": _box_refresh_running,
        "last_error": _box_refresh_error,
        "last_result": _box_refresh_last,
        "last_updated": last_updated,
    }


@router.post("/saved-roster")
def save_roster(body: SaveRosterRequest) -> dict[str, Any]:
    """Persist a valid full roster for a slate (upsert; last save wins)."""
    from ptlive.api.app import app

    cfg: AppConfig = app.state.cfg
    try:
        slate = date.fromisoformat(body.slate_date.strip())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid slate_date") from exc

    result = roster_builder_db.save_roster_for_slate(
        cfg,
        season=cfg.mlb_season,
        slate_date=slate,
        assignments=body.assignments,
    )
    if not result.get("ok"):
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Roster is not valid",
                "violations": result.get("violations") or [],
                "filled_slots": result.get("filled_slots"),
                "required_slots": result.get("required_slots"),
            },
        )
    roster_builder_db.invalidate_builder_cache(season=cfg.mlb_season)
    return result


@router.post("/validate")
def validate_assignment(body: dict[str, Any]) -> dict[str, Any]:
    """
    Validate tier caps for a set of assigned cards (by card_id list or full card dicts).
    """
    cards_in = body.get("cards") or []
    assigned: list[dict[str, Any]] = []
    for item in cards_in:
        if isinstance(item, dict) and "card_value" in item:
            assigned.append(item)
        else:
            continue
    valid = roster_valid(assigned)
    violations = tier_violations(assigned)
    from ptlive.roster.rules import tier_slot_usage

    return {
        "valid": valid,
        "violations": violations,
        "tier_slots": tier_slot_usage(assigned),
    }


@router.get("/optimizer/status")
def optimizer_status() -> dict[str, Any]:
    from ptlive.api.app import app
    from ptlive.roster.optimizer_service import optimizer_status as _status

    cfg: AppConfig = app.state.cfg
    return _status(cfg)


@router.post("/optimize")
def optimize_roster(body: OptimizeRosterRequest) -> dict[str, Any]:
    from ptlive.api.app import app
    from ptlive.roster.optimizer_service import run_roster_optimize

    src = body.projection_source.strip().lower()
    if src not in ("batx", "rotowire", "odds"):
        raise HTTPException(
            status_code=400,
            detail="projection_source must be 'batx', 'rotowire', or 'odds'",
        )
    cfg: AppConfig = app.state.cfg
    try:
        return run_roster_optimize(
            cfg,
            projection_source=src,  # type: ignore[arg-type]
            rp_max_rating=body.rp_max_rating,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
