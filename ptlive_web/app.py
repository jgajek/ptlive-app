"""
PT Live management API — run:

  uvicorn ptlive_web.app:app --reload --host 127.0.0.1 --port 8765
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from fantasy_mlb.pt_card_export import live_card_rows, read_pt_card_csv
from ptlive_web import rules
from ptlive_web.roster import roster_from_payload, validate_roster

app = FastAPI(title="PT Live Tools", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_DEFAULT_CARDS = Path("data/pt_card_list.csv")


@app.get("/")
def home() -> JSONResponse:
    return JSONResponse(
        {
            "service": "ptlive_web",
            "docs": "/docs",
            "spa_dev": "http://127.0.0.1:5173",
            "hint": "Run Vite from client/ (npm run dev); API on port 8765.",
        }
    )


@app.get("/api/pt-live/rules")
def get_rules() -> JSONResponse:
    return JSONResponse(
        {
            "slots": list(rules.ALL_SLOTS),
            "roster_size": rules.ROSTER_SIZE,
            "tier_caps": {
                "perfect": rules.MAX_PERFECT,
                "diamond": rules.MAX_DIAMOND,
                "gold": rules.MAX_GOLD,
            },
            "tier_export_mapping": rules.TIER_TO_BUCKET,
            "deadlines": {
                "submit_minutes_before_first_game": rules.SUBMIT_BEFORE_FIRST_GAME_MINUTES,
                "no_games_lock_et": rules.NO_GAMES_DEADLINE_TIME_ET,
                "leaderboard_update_after_et": rules.LEADERBOARD_UPDATE_AFTER_ET,
            },
            "ohtani_bref_ids": sorted(rules.OHTANI_BREF_IDS),
            "scoring_module": "fantasy_mlb.scoring",
        }
    )


@app.get("/api/cards/live")
def get_live_cards(season: int = 2026, path: str | None = None) -> JSONResponse:
    csv_path = Path(path) if path else _DEFAULT_CARDS
    if not csv_path.is_file():
        raise HTTPException(404, f"Card export not found: {csv_path}")
    _, rows = read_pt_card_csv(csv_path)
    cards = live_card_rows(rows, season=season)
    return JSONResponse({"season": season, "count": len(cards), "cards": cards})


@app.post("/api/roster/validate")
def post_validate_roster(body: dict) -> JSONResponse:
    try:
        roster = roster_from_payload(body)
    except (KeyError, TypeError, ValueError) as e:
        raise HTTPException(400, str(e)) from e
    errors = validate_roster(roster)
    return JSONResponse({"ok": len(errors) == 0, "errors": errors, "date": roster.date_iso})
