"""PT Live player card browse and detail API."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from ptlive.api import player_cards_db
from ptlive.config import AppConfig

router = APIRouter(prefix="/api/player-cards", tags=["player-cards"])


def _cfg(request: Request) -> AppConfig:
    return request.app.state.cfg


@router.get("")
def list_player_cards(
    request: Request,
    season: int | None = None,
    q: str | None = Query(default=None, description="Search name, franchise, or card title"),
    tier: str | None = None,
    position_label: str | None = None,
    franchise: str | None = None,
    mlb_team_id: int | None = None,
    has_mlbam: bool | None = None,
) -> dict:
    cfg = _cfg(request)
    return player_cards_db.load_player_cards_list_payload(
        cfg,
        season=season,
        q=q,
        tier=tier,
        position_label=position_label,
        franchise=franchise,
        mlb_team_id=mlb_team_id,
        has_mlbam=has_mlbam,
    )


@router.get("/by-mlbam/{mlbam_id}")
def player_card_by_mlbam(request: Request, mlbam_id: int, season: int | None = None) -> dict:
    cfg = _cfg(request)
    detail = player_cards_db.load_player_card_detail_payload(
        cfg, mlbam_id=mlbam_id, season=season
    )
    if not detail:
        raise HTTPException(status_code=404, detail="No PT card found for this MLB player")
    return detail


@router.get("/{card_id}")
def player_card_detail(request: Request, card_id: int, season: int | None = None) -> dict:
    cfg = _cfg(request)
    detail = player_cards_db.load_player_card_detail_payload(
        cfg, card_id=card_id, season=season
    )
    if not detail:
        raise HTTPException(status_code=404, detail="Player card not found")
    return detail
