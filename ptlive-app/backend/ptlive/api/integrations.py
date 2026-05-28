"""Sync status and manual third-party fetch triggers."""

from __future__ import annotations

import threading
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from ptlive.api import integrations_db
from ptlive.api.mlb_sync_jobs import MLB_JOBS, run_mlb_job
from ptlive.config import AppConfig

router = APIRouter(prefix="/api/sync", tags=["sync"])

_savant_lock = threading.Lock()
_savant_running = False
_savant_last_result: dict[str, Any] | None = None
_savant_last_error: str | None = None

_mlb_lock = threading.Lock()
_mlb_running_job: str | None = None
_mlb_last_error: str | None = None
_mlb_last_exit_code: int | None = None

_crosswalk_lock = threading.Lock()
_crosswalk_running = False
_crosswalk_last_result: dict[str, Any] | None = None
_crosswalk_last_error: str | None = None

_odds_lock = threading.Lock()
_odds_running = False
_odds_last_result: dict[str, Any] | None = None
_odds_last_error: str | None = None

MlbJobId = Literal[
    "hub_full",
    "boxscores_live",
    "boxscores_today",
    "boxscores_season",
]


class OddsApiKeyRequest(BaseModel):
    api_key: str = Field(min_length=8)


class OddsApiBudgetRequest(BaseModel):
    api_key: str | None = Field(
        default=None,
        description="Optional key for this request only (otherwise stored key or ODDS_API_KEY).",
    )


class OddsApiFetchRequest(BaseModel):
    date_iso: str | None = Field(
        default=None,
        description="Calendar date YYYY-MM-DD (default: today America/New_York).",
    )
    include_alts: bool = True
    api_key: str | None = Field(
        default=None,
        description="Optional key for this fetch (otherwise stored key or ODDS_API_KEY).",
    )


class SavantSyncRequest(BaseModel):
    season: int | None = None


class MlbSyncRequest(BaseModel):
    job: MlbJobId
    force_boxscores: bool = Field(
        default=False,
        description="Re-fetch final boxscores even if recently synced (live window only).",
    )


def _run_crosswalk_background() -> None:
    global _crosswalk_running, _crosswalk_last_result, _crosswalk_last_error
    try:
        from ptlive.sync.crosswalk_sync import run_refresh_crosswalk

        _crosswalk_last_result = run_refresh_crosswalk()
        _crosswalk_last_error = None
    except Exception as exc:
        _crosswalk_last_error = str(exc)
        _crosswalk_last_result = None
    finally:
        _crosswalk_running = False
        _crosswalk_lock.release()


def _run_mlb_background(job: str, *, force_boxscores: bool) -> None:
    global _mlb_running_job, _mlb_last_error, _mlb_last_exit_code
    try:
        code = run_mlb_job(job, force_boxscores=force_boxscores)
        _mlb_last_exit_code = code
        _mlb_last_error = None if code == 0 else f"Sync exited with code {code}"
    except Exception as exc:
        _mlb_last_exit_code = 1
        _mlb_last_error = str(exc)
    finally:
        _mlb_running_job = None
        _mlb_lock.release()


def _run_odds_background(
    *,
    date_iso: str | None,
    include_alts: bool,
    api_key: str | None,
) -> None:
    global _odds_running, _odds_last_result, _odds_last_error
    from datetime import date as date_type

    from ptlive.api.app import app
    from ptlive.sync.odds_api_sync import run_odds_api_fetch

    cfg: AppConfig = app.state.cfg
    try:
        prop_date = date_type.fromisoformat(date_iso) if date_iso else None
        _odds_last_result = run_odds_api_fetch(
            cfg,
            prop_date=prop_date,
            include_alts=include_alts,
            api_key=api_key,
        )
        _odds_last_error = None
    except Exception as exc:
        _odds_last_error = str(exc)
        _odds_last_result = None
    finally:
        _odds_running = False
        _odds_lock.release()


def _run_savant_background(season: int) -> None:
    global _savant_running, _savant_last_result, _savant_last_error
    try:
        from ptlive.sync.savant_sync import run_savant_sync

        _savant_last_result = run_savant_sync(season=season)
        _savant_last_error = None
    except Exception as exc:
        _savant_last_error = str(exc)
        _savant_last_result = None
    finally:
        _savant_running = False
        _savant_lock.release()


@router.get("/status")
def sync_status() -> dict[str, Any]:
    from ptlive.api.app import app

    cfg: AppConfig = app.state.cfg
    body = integrations_db.get_sync_status(cfg)
    body["savant_job"] = {
        "running": _savant_running,
        "last_error": _savant_last_error,
        "last_result": _savant_last_result,
    }
    body["mlb_job"] = {
        "running": _mlb_running_job is not None,
        "job": _mlb_running_job,
        "last_error": _mlb_last_error,
        "last_exit_code": _mlb_last_exit_code,
    }
    body["crosswalk_job"] = {
        "running": _crosswalk_running,
        "last_error": _crosswalk_last_error,
        "last_result": _crosswalk_last_result,
    }
    body["odds_api_job"] = {
        "running": _odds_running,
        "last_error": _odds_last_error,
        "last_result": _odds_last_result,
    }
    return body


@router.get("/runs/{run_id}")
def sync_run(run_id: str) -> dict[str, Any]:
    from ptlive.api.app import app

    cfg: AppConfig = app.state.cfg
    run = integrations_db.get_run(cfg, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Sync run not found")
    return run


@router.post("/crosswalk/refresh")
def trigger_crosswalk_refresh(background_tasks: BackgroundTasks) -> dict[str, Any]:
    """Reload Chadwick register + manual crosswalk; cards link via brefid join."""
    global _crosswalk_running
    if not _crosswalk_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Crosswalk refresh already in progress")

    _crosswalk_running = True
    background_tasks.add_task(_run_crosswalk_background)
    return {
        "status": "started",
        "message": "Crosswalk refresh running in background. Refresh Sync page for status.",
    }


@router.post("/mlb")
def trigger_mlb_sync(
    background_tasks: BackgroundTasks,
    body: MlbSyncRequest,
) -> dict[str, Any]:
    """Run one MLB Stats API → Hub (Postgres) fetch type in the background."""
    global _mlb_running_job

    if body.job not in MLB_JOBS:
        raise HTTPException(status_code=400, detail=f"Unknown job: {body.job}")

    if not _mlb_lock.acquire(blocking=False):
        raise HTTPException(
            status_code=409,
            detail=(
                f"MLB sync already in progress"
                + (f" ({_mlb_running_job})" if _mlb_running_job else "")
            ),
        )

    meta = MLB_JOBS[body.job]
    _mlb_running_job = body.job
    background_tasks.add_task(
        _run_mlb_background, body.job, force_boxscores=body.force_boxscores
    )
    return {
        "status": "started",
        "job": body.job,
        "label": meta["label"],
        "message": f"{meta['label']} running in background. Refresh for status.",
    }


@router.post("/odds-api/budget")
def odds_api_budget(body: OddsApiBudgetRequest | None = None) -> dict[str, Any]:
    """Read credit headers from a free Odds API call (requires configured key)."""
    from ptlive.api.app import app
    from ptlive.sync.odds_api_sync import fetch_budget

    cfg: AppConfig = app.state.cfg
    key = (body.api_key if body else None) or None
    if key is not None:
        key = key.strip() or None
    try:
        return fetch_budget(cfg, api_key=key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        detail = str(exc)
        if "401" in detail and "Unauthorized" in detail:
            raise HTTPException(status_code=400, detail=detail) from exc
        raise HTTPException(status_code=502, detail=detail) from exc


@router.put("/odds-api/key")
def save_odds_api_key(body: OddsApiKeyRequest) -> dict[str, Any]:
    from ptlive.api.app import app
    from ptlive.db import odds_api as odds_db
    from ptlive.db import pg

    cfg: AppConfig = app.state.cfg
    key = body.api_key.strip()
    try:
        with pg.connection(cfg) as conn:
            odds_db.set_stored_api_key(conn, key)
            conn.commit()
            verified = odds_db.get_stored_api_key(conn)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if verified != key:
        raise HTTPException(
            status_code=500,
            detail="API key was not persisted (check database permissions).",
        )
    return {
        "status": "saved",
        "api_key_masked": odds_db.mask_api_key(key),
        "api_key_source": "database",
    }


@router.delete("/odds-api/key")
def delete_odds_api_key() -> dict[str, str]:
    from ptlive.api.app import app
    from ptlive.db import odds_api as odds_db
    from ptlive.db import pg

    cfg: AppConfig = app.state.cfg
    with pg.connection(cfg) as conn:
        odds_db.clear_stored_api_key(conn)
        conn.commit()
    return {"status": "cleared"}


@router.post("/odds-api/fetch")
def trigger_odds_api_fetch(
    background_tasks: BackgroundTasks,
    body: OddsApiFetchRequest | None = None,
) -> dict[str, Any]:
    global _odds_running
    if not _odds_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Odds API fetch already in progress")

    req = body or OddsApiFetchRequest()
    _odds_running = True
    api_key = (req.api_key or "").strip() or None
    background_tasks.add_task(
        _run_odds_background,
        date_iso=req.date_iso,
        include_alts=req.include_alts,
        api_key=api_key,
    )
    return {
        "status": "started",
        "date_iso": req.date_iso,
        "message": "Odds API fetch running in background. Refresh Sync page for status.",
    }


@router.post("/savant")
def trigger_savant_sync(
    background_tasks: BackgroundTasks,
    body: SavantSyncRequest | None = None,
) -> dict[str, Any]:
    from ptlive.api.app import app

    global _savant_running
    if not _savant_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Baseball Savant sync already in progress")

    cfg: AppConfig = app.state.cfg
    season = (body.season if body else None) or cfg.mlb_season
    _savant_running = True
    background_tasks.add_task(_run_savant_background, season)
    return {
        "status": "started",
        "season": season,
        "message": "Baseball Savant sync running in background. Refresh Sync page for status.",
    }


@router.post("/pt-cards/import")
async def import_pt_cards(
    file: UploadFile = File(...),
    season: int | None = Form(None),
    force: bool = Form(False),
) -> dict[str, Any]:
    """Import OOTP pt_card_list.csv into pt_cards tables."""
    from ptlive.api.app import app
    from ptlive.sync.pt_cards import import_pt_cards_csv

    cfg: AppConfig = app.state.cfg
    if not file.filename:
        raise HTTPException(status_code=400, detail="CSV file required.")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file.")
    try:
        return import_pt_cards_csv(
            cfg,
            file_bytes=data,
            filename=file.filename,
            season=season,
            force=force,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/thebatx/import")
async def import_thebatx(
    slate_date: str = Form(..., description="Slate calendar date YYYY-MM-DD (ET scoring day)"),
    hitter_file: UploadFile | None = File(None),
    sp_file: UploadFile | None = File(None),
    season: int | None = Form(None),
    force: bool = Form(False),
) -> dict[str, Any]:
    """Import THE BAT X hitter and/or SP projection CSV exports."""
    from datetime import date as date_type

    from ptlive.api.app import app
    from ptlive.sync.thebatx import import_thebatx_upload

    cfg: AppConfig = app.state.cfg
    try:
        parsed_date = date_type.fromisoformat(slate_date.strip())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="slate_date must be YYYY-MM-DD") from exc

    hitter_bytes = None
    sp_bytes = None
    hitter_name = None
    sp_name = None
    if hitter_file and hitter_file.filename:
        hitter_bytes = await hitter_file.read()
        hitter_name = hitter_file.filename
        if not hitter_bytes:
            raise HTTPException(status_code=400, detail="Empty hitter CSV.")
    if sp_file and sp_file.filename:
        sp_bytes = await sp_file.read()
        sp_name = sp_file.filename
        if not sp_bytes:
            raise HTTPException(status_code=400, detail="Empty starter CSV.")
    if not hitter_bytes and not sp_bytes:
        raise HTTPException(status_code=400, detail="Upload at least one CSV (hitters and/or starters).")

    try:
        return import_thebatx_upload(
            cfg,
            slate_date=parsed_date,
            hitter_bytes=hitter_bytes,
            hitter_filename=hitter_name,
            sp_bytes=sp_bytes,
            sp_filename=sp_name,
            season=season,
            force=force,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/rotowire/import")
async def import_rotowire(
    slate_date: str = Form(..., description="Slate calendar date YYYY-MM-DD"),
    file: UploadFile = File(...),
    season: int | None = Form(None),
    force: bool = Form(False),
) -> dict[str, Any]:
    """Import RotoWire daily projections CSV (mlb-daily-projections-All.csv)."""
    from datetime import date as date_type

    from ptlive.api.app import app
    from ptlive.sync.rotowire import import_rotowire_upload

    cfg: AppConfig = app.state.cfg
    try:
        parsed_date = date_type.fromisoformat(slate_date.strip())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="slate_date must be YYYY-MM-DD") from exc

    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing CSV file.")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty CSV.")

    try:
        return import_rotowire_upload(
            cfg,
            slate_date=parsed_date,
            file_bytes=data,
            filename=file.filename,
            season=season,
            force=force,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
