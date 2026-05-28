"""MLB Hub sync job definitions and runners (invoked from API)."""

from __future__ import annotations

from typing import Any

from ptlive.sync.boxscore_sync import run_boxscore_sync
from ptlive.sync.run import run_sync

MLB_JOBS: dict[str, dict[str, Any]] = {
    "hub_full": {
        "label": "Hub sync",
        "description": "Teams, 40-man rosters, recent transactions, and standard season stat lines.",
        "sync_kinds": ["rosters+transactions"],
        "cli_hint": "make sync",
    },
    "boxscores_live": {
        "label": "Boxscores (live window)",
        "description": (
            "Scoring day through calendar today (ET): schedule games, boxscores, player lines. "
            "Before 8 AM ET the scoring day is the prior calendar date."
        ),
        "sync_kinds": ["boxscores-live"],
        "cli_hint": "make sync-boxscores",
    },
    "boxscores_today": {
        "label": "Boxscores (today only)",
        "description": "Today's schedule and boxscores only.",
        "sync_kinds": ["boxscores"],
        "cli_hint": "python -m ptlive.sync --boxscores",
    },
    "boxscores_season": {
        "label": "Boxscores (season backfill)",
        "description": (
            "Backfill from BOXSCORE_SEASON_START through today — slow; many API calls."
        ),
        "sync_kinds": ["boxscores-season"],
        "cli_hint": "make sync-season",
        "slow": True,
    },
}


def run_mlb_job(job: str, *, force_boxscores: bool = False) -> int:
    if job == "hub_full":
        return run_sync(rosters=True, transactions=True)
    if job == "boxscores_live":
        return run_boxscore_sync(live=True, force=force_boxscores)
    if job == "boxscores_today":
        return run_boxscore_sync()
    if job == "boxscores_season":
        return run_boxscore_sync(season_backfill=True)
    raise ValueError(f"Unknown MLB sync job: {job}")
