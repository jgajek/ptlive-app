"""Precompute rolling period PP (7 hitter team games / 5 SP or RP apps)."""

from __future__ import annotations

from typing import Any

from ptlive.api.player_pp_history import fetch_player_pp_game_log
from ptlive.roster.roster_pp_period import (
    _bulk_hitter_team_period_totals,
    _bulk_pitcher_period_totals,
)
from ptlive.season_pp import rolling_store


def fetch_distinct_mlbam_ids(conn: Any, *, season: int) -> list[int]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select distinct mlbam_id
            from public.player_game_lines
            where season = %s and mlbam_id is not null
            order by mlbam_id
            """,
            (season,),
        )
        return [int(row[0]) for row in cur.fetchall()]


def fetch_latest_team_by_mlbam(
    conn: Any,
    *,
    season: int,
    mlbam_ids: list[int],
) -> dict[int, int | None]:
    if not mlbam_ids:
        return {}
    with conn.cursor() as cur:
        cur.execute(
            """
            select distinct on (pgl.mlbam_id)
              pgl.mlbam_id,
              case lower(pgl.team_side)
                when 'home' then g.home_team_id
                else g.away_team_id
              end as mlb_team_id
            from public.player_game_lines pgl
            join public.games g on g.game_pk = pgl.game_pk
            where pgl.season = %s
              and pgl.mlbam_id = any(%s::int[])
            order by pgl.mlbam_id, pgl.game_date desc, pgl.game_pk desc
            """,
            (season, mlbam_ids),
        )
        return {
            int(mlbam_id): int(team_id) if team_id is not None else None
            for mlbam_id, team_id in cur.fetchall()
        }


def compute_period_rows(
    conn: Any,
    *,
    season: int,
    mlbam_ids: list[int],
) -> list[tuple[int, int | None, float, float, float]]:
    if not mlbam_ids:
        return []

    teams_by_id = fetch_latest_team_by_mlbam(conn, season=season, mlbam_ids=mlbam_ids)
    player_teams = {
        mid: tid for mid, tid in teams_by_id.items() if tid is not None
    }
    no_team = [mid for mid in mlbam_ids if teams_by_id.get(mid) is None]

    bat_cache = _bulk_hitter_team_period_totals(
        conn, season=season, player_teams=player_teams
    )
    for mid in no_team:
        log = fetch_player_pp_game_log(
            conn, season=season, mlbam_id=mid, view="hitter"
        )
        bat_cache[mid] = float(log.get("period_total") or 0)

    sp_cache = _bulk_pitcher_period_totals(
        conn, season=season, mlbam_ids=mlbam_ids, view="sp"
    )
    rp_cache = _bulk_pitcher_period_totals(
        conn, season=season, mlbam_ids=mlbam_ids, view="rp"
    )

    rows: list[tuple[int, int | None, float, float, float]] = []
    for mid in mlbam_ids:
        rows.append(
            (
                mid,
                teams_by_id.get(mid),
                bat_cache.get(mid, 0.0),
                sp_cache.get(mid, 0.0),
                rp_cache.get(mid, 0.0),
            )
        )
    return rows


def run_rolling_period_precompute(
    conn: Any,
    *,
    season: int,
    computed_at: str,
) -> dict[str, Any]:
    mlbam_ids = fetch_distinct_mlbam_ids(conn, season=season)
    if not mlbam_ids:
        return {"rows_upserted": 0, "deleted_previous": 0, "players": 0}

    period_rows = compute_period_rows(conn, season=season, mlbam_ids=mlbam_ids)
    deleted = rolling_store.delete_season_rows(conn, season=season)
    inserted = rolling_store.upsert_period_rows(
        conn,
        season=season,
        rows=period_rows,
        computed_at=computed_at,
    )
    return {
        "rows_upserted": inserted,
        "deleted_previous": deleted,
        "players": len(mlbam_ids),
    }
