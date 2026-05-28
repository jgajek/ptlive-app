"""Head-to-head matchup API."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from ptlive.api import h2h_db
from ptlive.config import AppConfig

router = APIRouter(prefix="/api/h2h", tags=["h2h"])


def _cfg(request: Request) -> AppConfig:
    return request.app.state.cfg


@router.get("/matchup")
def h2h_matchup(
    request: Request,
    hitter_mlbam_id: int = Query(..., description="MLBAM id of the hitter"),
    pitcher_mlbam_id: int = Query(..., description="MLBAM id of the pitcher"),
    season: int | None = None,
) -> dict:
    cfg = _cfg(request)
    season = season or cfg.mlb_season
    payload = h2h_db.load_h2h_matchup_payload(
        cfg,
        season=season,
        hitter_mlbam_id=hitter_mlbam_id,
        pitcher_mlbam_id=pitcher_mlbam_id,
    )
    if not payload:
        raise HTTPException(
            status_code=404,
            detail="No precomputed matchup for this pair. Run Savant sync to rebuild the H2H grid.",
        )
    return payload


@router.get("/status")
def h2h_status(request: Request, season: int | None = None) -> dict:
    cfg = _cfg(request)
    season = season or cfg.mlb_season
    from ptlive.db import pg

    with pg.connection(cfg) as conn:
        return h2h_db.h2h_grid_status(conn, season=season)
