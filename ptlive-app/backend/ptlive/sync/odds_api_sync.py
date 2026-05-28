"""Fetch today's MLB player props from The Odds API into Postgres."""

from __future__ import annotations

import os
from datetime import date
from typing import Any

from ptlive.config import AppConfig
from ptlive.db import odds_api as odds_db
from ptlive.db import pg
from ptlive.odds_api.client import OddsClient
from ptlive.odds_api.game_lines import attach_team_ids, parse_sport_game_lines
from ptlive.odds_api.markets import ALL_PROP_MARKETS_WITH_ALTS
from ptlive.odds_api.parse import parse_event_props, player_prop_rows


def today_et() -> date:
    """Default prop slate date (8 AM ET rollover)."""
    from ptlive.roster.daily_pp import scoring_day_et

    return scoring_day_et()


def resolve_api_key(cfg: AppConfig, override: str | None = None) -> str:
    """Request override → saved Sync page key → ODDS_API_KEY env."""
    if override and override.strip():
        return override.strip()
    with pg.connection(cfg) as conn:
        stored = odds_db.get_stored_api_key(conn)
    if stored:
        return stored
    env = (os.environ.get("ODDS_API_KEY") or "").strip()
    if env:
        return env
    raise ValueError(
        "No Odds API key configured. Enter a key on the Sync page or set ODDS_API_KEY."
    )


def active_api_key_source(
    *,
    stored_key: str | None,
    env_key: str | None,
    override: str | None = None,
) -> str | None:
    if override and override.strip():
        return "request"
    if stored_key:
        return "database"
    if env_key:
        return "environment"
    return None


def fetch_budget(cfg: AppConfig, *, api_key: str | None = None) -> dict[str, Any]:
    import requests

    key = resolve_api_key(cfg, api_key)
    client = OddsClient(api_key=key)
    try:
        info = client.budget_info()
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 401:
            raise ValueError(
                "Invalid Odds API key (401 Unauthorized). Check the key on the Sync page."
            ) from exc
        raise
    return {
        **info,
        "api_key_masked": odds_db.mask_api_key(key),
        "has_api_key": True,
    }


def _assert_odds_schema(conn: Any) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            select to_regclass('public.odds_api_player_props'),
                   to_regclass('public.odds_api_game_lines')
            """
        )
        props_tbl, game_lines_tbl = cur.fetchone()
    if not props_tbl or not game_lines_tbl:
        missing = []
        if not props_tbl:
            missing.append("odds_api_player_props")
        if not game_lines_tbl:
            missing.append("odds_api_game_lines")
        raise RuntimeError(
            f"Database migration missing ({', '.join(missing)}). "
            "Run: docker compose build migrate && docker compose run --rm migrate"
        )


def run_odds_api_fetch(
    cfg: AppConfig,
    *,
    prop_date: date | None = None,
    api_key: str | None = None,
    include_alts: bool = True,
) -> dict[str, Any]:
    day = prop_date or today_et()
    with pg.connection(cfg) as conn:
        _assert_odds_schema(conn)

    key = resolve_api_key(cfg, api_key)
    cache_dir = cfg.mlb_cache_dir
    if cache_dir is not None:
        cache_dir = cache_dir.parent / "odds_api_cache"
    client = OddsClient(api_key=key, cache_dir=cache_dir)
    markets = ALL_PROP_MARKETS_WITH_ALTS if include_alts else tuple(
        m for m in ALL_PROP_MARKETS_WITH_ALTS if "_alternate" not in m
    )

    game_line_rows: list[dict[str, Any]] = []
    game_lines_error: str | None = None
    try:
        sport_events = client.sport_odds(use_cache=False)
        game_line_rows = parse_sport_game_lines(sport_events)
    except Exception as exc:
        game_lines_error = str(exc)

    events = client.events()
    all_rows: list[dict[str, Any]] = []
    events_fetched = 0
    events_skipped = 0
    errors: list[str] = []
    if game_lines_error:
        errors.append(f"game lines: {game_lines_error}")

    for ev in events:
        eid = ev["id"]
        matchup = f"{ev.get('away_team', '?')} @ {ev.get('home_team', '?')}"
        try:
            data = client.event_props(eid, markets=markets, use_cache=False)
        except Exception as exc:
            events_skipped += 1
            errors.append(f"{matchup}: {exc}")
            continue
        players = parse_event_props(data)
        if not players:
            events_skipped += 1
            continue
        all_rows.extend(player_prop_rows(players))
        events_fetched += 1

    batters = sum(1 for r in all_rows if r["role"] == "batter")
    batters_full = sum(
        1 for r in all_rows if r["role"] == "batter" and r.get("has_required_markets")
    )
    sp = sum(1 for r in all_rows if r["role"] == "SP")
    sp_full = sum(1 for r in all_rows if r["role"] == "SP" and r.get("has_required_markets"))
    rp = sum(1 for r in all_rows if r["role"] == "RP")

    metadata = {
        "prop_date": day.isoformat(),
        "game_lines_listed": len(game_line_rows),
        "game_lines_credits": client.last_usage_cost,
        "events_listed": len(events),
        "events_fetched": events_fetched,
        "events_skipped": events_skipped,
        "player_rows": len(all_rows),
        "batters": batters,
        "batters_fully_priced": batters_full,
        "sp": sp,
        "sp_fully_priced": sp_full,
        "rp": rp,
        "credits_remaining": client.credits_remaining,
        "credits_used": client.credits_used,
        "markets_per_event": len(markets),
        "include_alts": include_alts,
        "errors": errors[:20],
    }

    with pg.connection(cfg) as conn:
        run_id = odds_db.start_fetch_run(conn, prop_date=day)
        team_ids = odds_db.team_ids_by_name(conn)
        attach_team_ids(game_line_rows, team_id_by_name=team_ids)
        conn.commit()
        try:
            game_lines_written = odds_db.replace_game_lines_for_date(
                conn, run_id=run_id, prop_date=day, rows=game_line_rows
            )
            rows_written = odds_db.replace_props_for_date(
                conn, run_id=run_id, prop_date=day, rows=all_rows
            )
            metadata["game_lines_written"] = game_lines_written
            metadata["rows_written"] = rows_written
            odds_db.finish_fetch_run(
                conn,
                run_id=run_id,
                status="success",
                metadata=metadata,
            )
            conn.commit()
        except Exception as exc:
            conn.rollback()
            odds_db.finish_fetch_run(
                conn,
                run_id=run_id,
                status="failed",
                metadata=metadata,
                error_message=str(exc),
            )
            conn.commit()
            raise

    return {
        "status": "success",
        "prop_date": day.isoformat(),
        "run_id": str(run_id),
        **metadata,
    }
