"""Sync MLB schedule + boxscores + player game lines into Postgres."""

from __future__ import annotations

import sys
from datetime import date, timedelta
from typing import Any

from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.mlb_api import MlbStatsClient
from ptlive.roster.daily_pp import boxscore_live_window_et, scoring_day_et, today_et
from ptlive.roster.live_score import linescore_from_api
from ptlive.sync.boxscore_fetch import (
    GameRow,
    game_row_from_schedule,
    game_status_from_boxscore,
    iter_dates_inclusive,
    parse_player_lines_from_boxscore,
    schedule_games_for_date,
)


def _season_start() -> date:
    import os

    raw = os.environ.get("BOXSCORE_SEASON_START", "2026-03-27").strip()
    return date.fromisoformat(raw)


def _fresh_minutes() -> int:
    import os

    return int(os.environ.get("BOXSCORE_FRESH_MINUTES", "20"))


def _sync_one_game(mlb: MlbStatsClient, conn: Any, game: GameRow) -> tuple[int, int]:
    box = mlb.boxscore(game.game_pk, use_disk_cache=False)
    ls_feed = mlb.linescore(game.game_pk, use_disk_cache=False)
    lines = parse_player_lines_from_boxscore(
        box,
        game_pk=game.game_pk,
        season=game.season,
        game_date=game.game_date,
    )
    abstract, detailed = game_status_from_boxscore(box, game=game)
    pg.replace_player_game_lines(conn, game.game_pk, lines)
    pg.mark_boxscore_synced(
        conn,
        game.game_pk,
        abstract_game_state=abstract,
        detailed_state=detailed,
        linescore=linescore_from_api(ls_feed),
    )
    return 1, len(lines)


def sync_boxscores_for_dates(
    conn: Any,
    cfg: AppConfig,
    *,
    start: date,
    end: date,
    fresh_minutes: int | None = None,
) -> dict[str, int]:
    mlb = MlbStatsClient(cache_dir=cfg.mlb_cache_dir, delay_s=0.12)
    counts = {
        "dates": 0,
        "games": 0,
        "boxscores_fetched": 0,
        "boxscores_skipped": 0,
        "player_lines": 0,
        "errors": 0,
    }

    for day in iter_dates_inclusive(start, end):
        date_iso = day.isoformat()
        games_raw = schedule_games_for_date(mlb, date_iso=date_iso)
        if not games_raw:
            continue
        counts["dates"] += 1
        print(f"  {date_iso}: {len(games_raw)} game(s)")

        for g in games_raw:
            game = game_row_from_schedule(g, season=cfg.mlb_season)
            try:
                pg.upsert_games(conn, [game])
                counts["games"] += 1

                if (
                    fresh_minutes is not None
                    and game.abstract_game_state == "Final"
                    and pg.boxscore_is_fresh(conn, game.game_pk, fresh_minutes=fresh_minutes)
                ):
                    counts["boxscores_skipped"] += 1
                    continue

                fetched, n_lines = _sync_one_game(mlb, conn, game)
                counts["boxscores_fetched"] += fetched
                counts["player_lines"] += n_lines
            except Exception as exc:
                counts["errors"] += 1
                print(f"    game {game.game_pk} failed: {exc}", file=sys.stderr)

    return counts


def run_boxscore_sync(
    *,
    date_iso: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    season_backfill: bool = False,
    live: bool = False,
    force: bool = False,
) -> int:
    cfg = AppConfig.from_env()
    today = today_et()

    if live:
        start, end = boxscore_live_window_et()
        fresh_minutes = None if force else _fresh_minutes()
        print(
            f"Live boxscore sync {start} → {end} (scoring day {scoring_day_et()})"
            + (
                f" (skip finals fetched < {fresh_minutes}m ago)"
                if fresh_minutes
                else " (force all)"
            )
        )
    elif season_backfill:
        start = _season_start()
        end = today
        fresh_minutes = None
        print(f"Season boxscore backfill {start} → {end} (season {cfg.mlb_season})")
    elif from_date or to_date:
        start = date.fromisoformat(from_date or to_date or today.isoformat())
        end = date.fromisoformat(to_date or from_date or today.isoformat())
        fresh_minutes = None
        print(f"Boxscore sync {start} → {end}")
    elif date_iso:
        start = end = date.fromisoformat(date_iso)
        fresh_minutes = None
        print(f"Boxscore sync for {date_iso}")
    else:
        start = end = today
        fresh_minutes = None
        print(f"Boxscore sync for today ({start})")

    if live:
        sync_kind = "boxscores-live"
    elif season_backfill:
        sync_kind = "boxscores-season"
    else:
        sync_kind = "boxscores"
    counts: dict[str, int] = {}

    with pg.connection(cfg) as conn:
        run_id = pg.start_sync_run(conn, sync_kind)
        try:
            counts = sync_boxscores_for_dates(
                conn,
                cfg,
                start=start,
                end=end,
                fresh_minutes=fresh_minutes,
            )
            pg.finish_sync_run(
                conn,
                run_id,
                status="success",
                rows_games=counts["games"],
                rows_boxscores=counts["boxscores_fetched"],
                rows_player_lines=counts["player_lines"],
                watermark_date=end.isoformat(),
            )
        except Exception as exc:
            err = str(exc)
            try:
                pg.finish_sync_run(conn, run_id, status="failed", error_message=err)
            except Exception as finish_exc:
                print(
                    f"Could not record boxscore sync failure: {finish_exc} "
                    f"(sync error: {err})",
                    file=sys.stderr,
                )
            print(f"Boxscore sync failed: {err}", file=sys.stderr)
            raise

    print(
        f"Done: dates={counts['dates']} games={counts['games']} "
        f"boxscores_fetched={counts['boxscores_fetched']} "
        f"skipped={counts['boxscores_skipped']} "
        f"player_lines={counts['player_lines']} errors={counts['errors']}"
    )
    return 1 if counts.get("errors") else 0
