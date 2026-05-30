"""Sync Baseball Savant season leaderboards into Postgres."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import psycopg2.extras

from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.sync.savant_fetch import (
    DATASETS,
    display_name,
    fetch_season_player_stats,
    fetch_season_team_stats,
)

SOURCE = "savant"


def start_integration_run(conn: Any, *, season: int, sync_kind: str = "full") -> UUID:
    with conn.cursor() as cur:
        cur.execute(
            """
            insert into integration_sync_runs (source, sync_kind, season, status)
            values (%s, %s, %s, 'running')
            returning id
            """,
            (SOURCE, sync_kind, season),
        )
        run_id = cur.fetchone()[0]
    conn.commit()
    return UUID(str(run_id))


def finish_integration_run(
    conn: Any,
    run_id: UUID,
    *,
    status: str,
    rows_batting: int = 0,
    rows_pitching: int = 0,
    error_message: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            update integration_sync_runs set
              status = %s,
              finished_at = %s,
              rows_batting = %s,
              rows_pitching = %s,
              error_message = %s,
              metadata = %s
            where id = %s
            """,
            (
                status,
                datetime.now(timezone.utc).isoformat(),
                rows_batting,
                rows_pitching,
                error_message,
                psycopg2.extras.Json(metadata) if metadata else None,
                str(run_id),
            ),
        )
    conn.commit()


def update_integration_run_metadata(
    conn: Any,
    run_id: UUID,
    *,
    metadata: dict[str, Any],
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            update integration_sync_runs set metadata = %s where id = %s
            """,
            (psycopg2.extras.Json(metadata), str(run_id)),
        )
    conn.commit()


def upsert_team_stats(
    conn: Any,
    *,
    season: int,
    role: str,
    teams: dict[int, dict[str, Any]],
    fetched_at: str,
) -> int:
    if not teams:
        return 0
    rows: list[tuple[Any, ...]] = []
    for mlb_team_id, stats in teams.items():
        rows.append(
            (
                season,
                int(mlb_team_id),
                role,
                stats.get("team"),
                psycopg2.extras.Json(dict(stats)),
                fetched_at,
            )
        )
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(
            cur,
            """
            insert into savant_team_stats (
              season, mlb_team_id, role, team_name, stats, fetched_at
            ) values %s
            on conflict (season, mlb_team_id, role) do update set
              team_name = excluded.team_name,
              stats = excluded.stats,
              fetched_at = excluded.fetched_at
            """,
            rows,
            page_size=100,
        )
    conn.commit()
    return len(rows)


def upsert_role_stats(
    conn: Any,
    *,
    season: int,
    role: str,
    players: dict[int, dict[str, Any]],
    fetched_at: str,
) -> int:
    if not players:
        return 0
    rows: list[tuple[Any, ...]] = []
    for mlbam_id, stats in players.items():
        payload = dict(stats)
        for ds in DATASETS:
            payload.pop(f"_{ds}_only", None)
        rows.append(
            (
                season,
                int(mlbam_id),
                role,
                display_name(stats),
                psycopg2.extras.Json(payload),
                fetched_at,
            )
        )
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(
            cur,
            """
            insert into savant_player_stats (
              season, mlbam_id, role, player_name, stats, fetched_at
            ) values %s
            on conflict (season, mlbam_id, role) do update set
              player_name = excluded.player_name,
              stats = excluded.stats,
              fetched_at = excluded.fetched_at
            """,
            rows,
            page_size=500,
        )
    conn.commit()
    return len(rows)


def savant_summary(conn: Any, *, season: int) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select role, count(*), max(fetched_at)
            from savant_player_stats
            where season = %s
            group by role
            """,
            (season,),
        )
        by_role = {
            str(role): {"count": int(count), "last_fetched_at": fetched.isoformat() if fetched else None}
            for role, count, fetched in cur.fetchall()
        }
        cur.execute(
            "select count(distinct mlbam_id) from savant_player_stats where season = %s",
            (season,),
        )
        distinct_players = int(cur.fetchone()[0] or 0)
        team_by_role: dict[str, Any] = {}
        try:
            cur.execute(
                """
                select role, count(*), max(fetched_at)
                from savant_team_stats
                where season = %s
                group by role
                """,
                (season,),
            )
            team_by_role = {
                str(role): {
                    "count": int(count),
                    "last_fetched_at": fetched.isoformat() if fetched else None,
                }
                for role, count, fetched in cur.fetchall()
            }
        except Exception as exc:
            if getattr(exc, "pgcode", None) != "42P01":
                raise
            conn.rollback()
    return {
        "season": season,
        "by_role": by_role,
        "distinct_players": distinct_players,
        "teams_by_role": team_by_role,
    }


def run_savant_sync(season: int | None = None, *, sync_kind: str = "full") -> dict[str, Any]:
    cfg = AppConfig.from_env()
    season = season or cfg.mlb_season
    fetched_at = datetime.now(timezone.utc).isoformat()
    meta: dict[str, Any] = {"season": season, "sync_kind": sync_kind}

    print(f"Savant: fetching leaderboards for {season}…")
    payload = fetch_season_player_stats(season)
    batters: dict[int, dict[str, Any]] = payload["batters"]
    pitchers: dict[int, dict[str, Any]] = payload["pitchers"]
    meta["datasets"] = payload["datasets"]

    from ptlive.api.mlb_services import fetch_mlb_teams_by_id

    abbr_to_team_id = {
        str(t["abbreviation"]).upper(): int(tid)
        for tid, t in fetch_mlb_teams_by_id(season).items()
        if t.get("abbreviation")
    }
    team_payload = fetch_season_team_stats(season, abbr_to_team_id)
    team_batters: dict[int, dict[str, Any]] = team_payload["batters"]
    team_pitchers: dict[int, dict[str, Any]] = team_payload["pitchers"]
    meta["team_counts"] = team_payload["counts"]

    with pg.connection(cfg) as conn:
        run_id = start_integration_run(conn, season=season, sync_kind=sync_kind)
        try:
            n_bat = upsert_role_stats(
                conn, season=season, role="batter", players=batters, fetched_at=fetched_at
            )
            n_pit = upsert_role_stats(
                conn, season=season, role="pitcher", players=pitchers, fetched_at=fetched_at
            )
            n_team_bat = upsert_team_stats(
                conn, season=season, role="batter", teams=team_batters, fetched_at=fetched_at
            )
            n_team_pit = upsert_team_stats(
                conn, season=season, role="pitcher", teams=team_pitchers, fetched_at=fetched_at
            )
            meta["rows_upserted"] = {
                "batter": n_bat,
                "pitcher": n_pit,
                "team_batter": n_team_bat,
                "team_pitcher": n_team_pit,
            }
            print(
                f"Savant: upserted {n_bat} batters, {n_pit} pitchers, "
                f"{n_team_bat} team offense, {n_team_pit} team pitching"
            )
            finish_integration_run(
                conn,
                run_id,
                status="success",
                rows_batting=n_bat,
                rows_pitching=n_pit,
                metadata=dict(meta),
            )
            h2h_meta: dict[str, Any]
            try:
                from ptlive.h2h.precompute import run_h2h_precompute

                print(f"H2H: precomputing matchup grid for {season}…")
                h2h_meta = run_h2h_precompute(
                    season=season,
                    savant_sync_run_id=run_id,
                    cfg=cfg,
                )
                meta["h2h_precompute"] = h2h_meta
                print(
                    f"H2H: {h2h_meta.get('pairs', 0)} pairs "
                    f"({h2h_meta.get('status', '?')})"
                )
            except Exception as h2h_exc:
                h2h_meta = {"status": "failed", "error": str(h2h_exc)}
                meta["h2h_precompute"] = h2h_meta
                print(f"H2H precompute failed (Savant sync still OK): {h2h_exc}", file=sys.stderr)
            update_integration_run_metadata(conn, run_id, metadata=meta)
            return {
                "status": "success",
                "run_id": str(run_id),
                "season": season,
                "counts": {
                    "batter": n_bat,
                    "pitcher": n_pit,
                    "team_batter": n_team_bat,
                    "team_pitcher": n_team_pit,
                },
                "h2h_precompute": h2h_meta,
            }
        except Exception as exc:
            finish_integration_run(
                conn,
                run_id,
                status="failed",
                rows_batting=0,
                rows_pitching=0,
                error_message=str(exc),
                metadata=meta,
            )
            raise


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Sync Baseball Savant player stats into Postgres.")
    ap.add_argument("--season", type=int, default=None, help="Season year (default MLB_SEASON)")
    args = ap.parse_args(argv)
    try:
        result = run_savant_sync(season=args.season)
        print(json.dumps(result, indent=2))
        return 0
    except Exception as exc:
        print(f"Savant sync failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
