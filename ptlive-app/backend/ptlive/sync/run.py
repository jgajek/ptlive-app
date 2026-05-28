"""Orchestrate MLB → Postgres sync jobs."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any
from uuid import UUID

from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.mlb_api import MlbStatsClient
from ptlive.sync.mlb_fetch import (
    fetch_player_bios,
    fetch_rosters,
    fetch_teams,
    fetch_transactions,
    transaction_date_range,
)


def _iso_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


def _sync_season_stats(conn: Any, cfg: AppConfig, mlb: MlbStatsClient) -> int:
    from ptlive.sync.mlb_season_stats_fetch import fetch_season_standard_stats

    print(f"Syncing standard season stats for {cfg.mlb_season}…")
    payload = fetch_season_standard_stats(cfg.mlb_season, client=mlb)
    n = pg.upsert_player_season_standard_stats(
        conn,
        season=cfg.mlb_season,
        batters=payload["batters"],
        pitchers=payload["pitchers"],
        fetched_at=_iso_now(),
    )
    counts = payload.get("counts") or {}
    print(
        f"  standard stats: {n} rows "
        f"({counts.get('batter', 0)} batters, {counts.get('pitcher', 0)} pitchers)"
    )
    return n


def _sync_rosters(conn: Any, cfg: AppConfig) -> dict[str, int]:
    mlb = MlbStatsClient(cache_dir=cfg.mlb_cache_dir, delay_s=0.12)
    sync_marker = _iso_now()
    counts = {"teams": 0, "players": 0, "roster": 0, "pruned": 0, "standard_stats": 0}

    teams = fetch_teams(mlb, season=cfg.mlb_season)
    counts["teams"] = pg.upsert_teams(conn, teams)

    rosters = fetch_rosters(mlb, season=cfg.mlb_season, teams=teams)
    counts["players"] = pg.upsert_players_minimal(conn, rosters)

    bios = fetch_player_bios(mlb, [r.mlbam_id for r in rosters])
    pg.upsert_player_bios(conn, bios)
    status_dates = {b.mlbam_id: b.status_date for b in bios}

    counts["roster"] = pg.upsert_roster_status(
        conn, rosters, status_dates=status_dates, sync_marker=sync_marker
    )
    counts["pruned"] = pg.prune_stale_roster(conn, sync_marker)
    counts["standard_stats"] = _sync_season_stats(conn, cfg, mlb)
    return counts


def _sync_transactions(conn: Any, cfg: AppConfig) -> int:
    mlb = MlbStatsClient(cache_dir=cfg.mlb_cache_dir, delay_s=0.12)
    start, end = transaction_date_range(lookback_days=cfg.transaction_lookback_days)
    txs = fetch_transactions(mlb, start_date=start, end_date=end)
    return pg.insert_transactions(conn, txs)


def run_sync(*, rosters: bool = True, transactions: bool = True) -> int:
    cfg = AppConfig.from_env()
    kind_parts: list[str] = []
    if rosters:
        kind_parts.append("rosters")
    if transactions:
        kind_parts.append("transactions")
    sync_kind = "+".join(kind_parts) or "empty"

    rows_teams = rows_players = rows_roster = rows_tx = 0
    watermark = None

    with pg.connection(cfg) as conn:
        run_id = pg.start_sync_run(conn, sync_kind)
        try:
            if rosters:
                print("Syncing teams + 40-man rosters…")
                rc = _sync_rosters(conn, cfg)
                rows_teams = rc.get("teams", 0)
                rows_players = rc.get("players", 0)
                rows_roster = rc.get("roster", 0)
                print(
                    f"  teams={rows_teams} players={rows_players} "
                    f"roster_rows={rows_roster} pruned={rc.get('pruned', 0)} "
                    f"standard_stats={rc.get('standard_stats', 0)}"
                )
            if transactions:
                start, end = transaction_date_range(
                    lookback_days=cfg.transaction_lookback_days
                )
                watermark = end.isoformat()
                print(f"Syncing transactions {start} → {end}…")
                rows_tx = _sync_transactions(conn, cfg)
                print(f"  transactions upserted: {rows_tx}")
            pg.finish_sync_run(
                conn,
                run_id,
                status="success",
                rows_teams=rows_teams,
                rows_players=rows_players,
                rows_roster=rows_roster,
                rows_transactions=rows_tx,
                watermark_date=watermark,
            )
        except Exception as exc:
            err = str(exc)
            try:
                pg.finish_sync_run(conn, run_id, status="failed", error_message=err)
            except Exception as finish_exc:
                print(
                    f"Could not record sync failure: {finish_exc} (sync error: {err})",
                    file=sys.stderr,
                )
            print(f"Sync failed: {err}", file=sys.stderr)
            raise

    print("Sync finished successfully.")
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Sync MLB data into PT Live Postgres.")
    ap.add_argument("--full", action="store_true", help="Rosters + transactions")
    ap.add_argument("--rosters", action="store_true", help="Teams + 40-man rosters only")
    ap.add_argument("--transactions", action="store_true", help="Transactions only")
    ap.add_argument("--boxscores", action="store_true", help="Sync boxscores (see --date)")
    ap.add_argument("--boxscores-live", action="store_true", help="Yesterday + today")
    ap.add_argument(
        "--boxscores-season",
        action="store_true",
        help="Backfill from BOXSCORE_SEASON_START through today",
    )
    ap.add_argument("--date", metavar="YYYY-MM-DD", help="Calendar date for --boxscores")
    ap.add_argument("--from", dest="from_date", metavar="YYYY-MM-DD", help="Start date")
    ap.add_argument("--to", dest="to_date", metavar="YYYY-MM-DD", help="End date")
    ap.add_argument("--force", action="store_true", help="Re-fetch all boxscores")
    args = ap.parse_args(argv)

    boxscore_mode = (
        args.boxscores or args.boxscores_live or args.boxscores_season or args.date
    )
    if boxscore_mode:
        from ptlive.sync.boxscore_sync import run_boxscore_sync

        try:
            return run_boxscore_sync(
                date_iso=args.date,
                from_date=args.from_date,
                to_date=args.to_date,
                season_backfill=args.boxscores_season,
                live=args.boxscores_live,
                force=args.force,
            )
        except Exception:
            return 1

    if not (args.full or args.rosters or args.transactions):
        args.full = True

    try:
        run_sync(
            rosters=args.full or args.rosters,
            transactions=args.full or args.transactions,
        )
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
