"""Slate dates for roster builder vs leaderboard (shared cutoff on the scoring day)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ptlive.config import AppConfig
from ptlive.mlb_api import MlbStatsClient
from ptlive.roster.daily_pp import scoring_day_et
from ptlive.roster.probable_matchups import (
    game_is_finished,
    schedule_games_with_probables,
)

TZ = ZoneInfo("America/New_York")
BUILDER_CUTOFF_MINUTES = 15


def parse_game_start_et(game: dict[str, Any]) -> datetime | None:
    raw = game.get("gameDate")
    if not raw:
        return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=ZoneInfo("UTC"))
        return dt.astimezone(TZ)
    except ValueError:
        return None


def earliest_scheduled_game(
    games: list[dict[str, Any]],
) -> tuple[datetime | None, dict[str, Any] | None]:
    best_start: datetime | None = None
    best_game: dict[str, Any] | None = None
    for game in games:
        start = parse_game_start_et(game)
        if start is None:
            continue
        if best_start is None or start < best_start:
            best_start = start
            best_game = game
    return best_start, best_game


def _matchup_label(game: dict[str, Any] | None) -> str | None:
    if not game:
        return None
    teams = game.get("teams") or {}
    away = ((teams.get("away") or {}).get("team") or {}).get("abbreviation") or ""
    home = ((teams.get("home") or {}).get("team") or {}).get("abbreviation") or ""
    away = str(away).strip()
    home = str(home).strip()
    if away and home:
        return f"{away} @ {home}"
    return None


def _iso_et(dt: datetime) -> str:
    return dt.astimezone(TZ).isoformat()


def _normalize_now(now: datetime | None) -> datetime:
    dt_now = now if now is not None else datetime.now(TZ)
    if dt_now.tzinfo is None:
        return dt_now.replace(tzinfo=TZ)
    return dt_now.astimezone(TZ)


def anchor_day_cutoff(
    mlb: MlbStatsClient,
    anchor_day: date,
) -> tuple[datetime | None, list[dict[str, Any]], datetime | None, dict[str, Any] | None]:
    """
    Cutoff for the scoring (anchor) day: 15 minutes before first pitch that day.
    """
    games = schedule_games_with_probables(mlb, date_iso=anchor_day.isoformat())
    first_start, first_game = earliest_scheduled_game(games)
    if first_start is None:
        return None, games, None, first_game
    cutoff = first_start - timedelta(minutes=BUILDER_CUTOFF_MINUTES)
    return cutoff, games, first_start, first_game


def _past_anchor_cutoff(dt_now: datetime, cutoff: datetime | None) -> bool:
    return cutoff is not None and dt_now >= cutoff


def _slate_payload(
    *,
    slate_date: date,
    scoring_day: date,
    games: list[dict[str, Any]],
    dt_now: datetime,
    anchor_cutoff: datetime | None,
    anchor_first_start: datetime | None,
    anchor_first_game: dict[str, Any] | None,
    role: str,
    before_cutoff: bool,
) -> dict[str, Any]:
    first_start, first_game = earliest_scheduled_game(games)
    slate_cutoff = (
        first_start - timedelta(minutes=BUILDER_CUTOFF_MINUTES) if first_start else None
    )
    seconds_until = (
        max(0, int((slate_cutoff - dt_now).total_seconds())) if slate_cutoff else 0
    )
    return {
        "slate_date": slate_date.isoformat(),
        "scoring_day": scoring_day.isoformat(),
        "anchor_day": scoring_day.isoformat(),
        "role": role,
        "before_anchor_cutoff": before_cutoff,
        "cutoff_minutes": BUILDER_CUTOFF_MINUTES,
        "anchor_cutoff_at": _iso_et(anchor_cutoff) if anchor_cutoff else None,
        "anchor_first_game_start": (
            _iso_et(anchor_first_start) if anchor_first_start else None
        ),
        "anchor_first_game_matchup": _matchup_label(anchor_first_game),
        "first_game_start": _iso_et(first_start) if first_start else None,
        "cutoff_at": _iso_et(slate_cutoff) if slate_cutoff else None,
        "first_game_matchup": _matchup_label(first_game),
        "games_on_slate": len(games),
        "games_remaining": sum(1 for g in games if not game_is_finished(g)),
        "server_now": _iso_et(dt_now),
        "is_next_slate": slate_date != scoring_day,
        "advance_reason": "past_anchor_cutoff" if not before_cutoff else None,
        "seconds_until_cutoff": seconds_until,
    }


def resolve_both_slates(
    cfg: AppConfig,
    *,
    now: datetime | None = None,
    client: MlbStatsClient | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, list[dict[str, Any]]]]:
    """
    Builder + leaderboard slates with one anchor-day schedule fetch and deduped slate dates.
    """
    dt_now = _normalize_now(now)
    scoring_day = scoring_day_et(now=dt_now)
    mlb = client or MlbStatsClient(cache_dir=cfg.mlb_cache_dir, delay_s=0.05)

    anchor_cutoff, anchor_games, anchor_first, anchor_game = anchor_day_cutoff(
        mlb, scoring_day
    )
    before = not _past_anchor_cutoff(dt_now, anchor_cutoff)

    if before:
        leaderboard_date = scoring_day - timedelta(days=1)
        builder_date = scoring_day
        advance_reason = None
    else:
        leaderboard_date = scoring_day
        builder_date = scoring_day + timedelta(days=1)
        advance_reason = "past_anchor_cutoff"

    schedules: dict[str, list[dict[str, Any]]] = {
        scoring_day.isoformat(): anchor_games,
    }
    for slate_date in (leaderboard_date, builder_date):
        key = slate_date.isoformat()
        if key not in schedules:
            schedules[key] = schedule_games_with_probables(mlb, date_iso=key)

    scoring_slate = _slate_payload(
        slate_date=leaderboard_date,
        scoring_day=scoring_day,
        games=schedules[leaderboard_date.isoformat()],
        dt_now=dt_now,
        anchor_cutoff=anchor_cutoff,
        anchor_first_start=anchor_first,
        anchor_first_game=anchor_game,
        role="leaderboard",
        before_cutoff=before,
    )
    builder_slate = _slate_payload(
        slate_date=builder_date,
        scoring_day=scoring_day,
        games=schedules[builder_date.isoformat()],
        dt_now=dt_now,
        anchor_cutoff=anchor_cutoff,
        anchor_first_start=anchor_first,
        anchor_first_game=anchor_game,
        role="builder",
        before_cutoff=before,
    )
    builder_slate["cutoff_minutes"] = BUILDER_CUTOFF_MINUTES
    builder_slate["advance_reason"] = advance_reason
    builder_slate["is_next_slate"] = builder_date != scoring_day
    return builder_slate, scoring_slate, schedules


def resolve_leaderboard_slate(
    cfg: AppConfig,
    *,
    now: datetime | None = None,
    client: MlbStatsClient | None = None,
) -> dict[str, Any]:
    """
    Leaderboard playing slate (lags builder by one slate at the anchor cutoff).

    Before anchor-day cutoff: previous calendar day.
    After anchor-day cutoff: current (anchor) day — even if those games are still live or final.
    """
    _builder, scoring, _schedules = resolve_both_slates(cfg, now=now, client=client)
    return scoring


def resolve_builder_slate(
    cfg: AppConfig,
    *,
    now: datetime | None = None,
    client: MlbStatsClient | None = None,
) -> dict[str, Any]:
    """
    Roster builder target slate (one slate ahead of leaderboard after anchor cutoff).

    Before anchor-day cutoff: current (anchor) day.
    After anchor-day cutoff: next calendar day.
    """
    builder, _scoring, _schedules = resolve_both_slates(cfg, now=now, client=client)
    return builder


# Backwards-compatible alias for leaderboard / saved-roster lookups.
resolve_scoring_slate = resolve_leaderboard_slate
