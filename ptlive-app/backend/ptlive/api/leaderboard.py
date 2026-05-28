"""Daily PP leaderboard API."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ptlive.api import leaderboard_service
from ptlive.config import AppConfig
from ptlive.roster.rules import ALL_SLOTS

router = APIRouter(prefix="/api/leaderboard", tags=["leaderboard"])


class LeaderboardRequest(BaseModel):
    date: str | None = Field(
        default=None,
        description=(
            "Slate / scoring day (YYYY-MM-DD) in US/Eastern; defaults to active builder slate."
        ),
    )
    assignments: dict[str, int] | None = Field(
        default=None,
        description="Optional roster override (slot → card_id). Omit with use_saved_roster.",
    )
    use_saved_roster: bool = Field(
        default=True,
        description="Load saved roster for the leaderboard playing slate when assignments omitted.",
    )


def _cfg() -> AppConfig:
    from ptlive.api.app import app

    return app.state.cfg


def _normalize_assignments(raw: dict[str, int]) -> dict[str, int]:
    out: dict[str, int] = {}
    for slot, card_id in raw.items():
        key = slot.strip().upper()
        if key not in ALL_SLOTS:
            continue
        if isinstance(card_id, int) and card_id > 0:
            out[key] = card_id
    return out


@router.post("")
def leaderboard(body: LeaderboardRequest) -> dict[str, Any]:
    cfg = _cfg()
    game_date = None
    if body.date:
        try:
            game_date = date.fromisoformat(body.date)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid date") from exc
    assign = None
    if body.assignments:
        assign = _normalize_assignments(body.assignments)
    return leaderboard_service.load_leaderboard(
        cfg,
        assignments=assign,
        game_date=game_date,
        use_saved_roster=body.use_saved_roster,
    )
