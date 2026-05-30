"""Postgres storage for precomputed rolling period PP totals."""

from __future__ import annotations

from typing import Any

import psycopg2.extras


def season_has_precomputed_rows(conn: Any, *, season: int) -> bool:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select exists(
                  select 1 from public.player_rolling_pp_period where season = %s
                )
                """,
                (season,),
            )
            row = cur.fetchone()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return False
            raise
    return bool(row and row[0])


def max_computed_at(conn: Any, *, season: int) -> str | None:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select max(computed_at)
                from public.player_rolling_pp_period
                where season = %s
                """,
                (season,),
            )
            row = cur.fetchone()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return None
            raise
    if not row or row[0] is None:
        return None
    val = row[0]
    return val.isoformat() if hasattr(val, "isoformat") else str(val)


def fetch_period_bulk(
    conn: Any,
    *,
    season: int,
    mlbam_ids: list[int],
) -> dict[int, dict[str, Any]]:
    if not mlbam_ids:
        return {}
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select
                  mlbam_id,
                  pp_bat_period,
                  pp_sp_period,
                  pp_rp_period
                from public.player_rolling_pp_period
                where season = %s
                  and mlbam_id = any(%s::int[])
                """,
                (season, mlbam_ids),
            )
            rows = cur.fetchall()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {}
            raise
    out: dict[int, dict[str, Any]] = {}
    for mlbam_id, bat, sp, rp in rows:
        out[int(mlbam_id)] = {
            "pp_bat_period": float(bat or 0),
            "pp_sp_period": float(sp or 0),
            "pp_rp_period": float(rp or 0),
        }
    return out


def attach_rolling_period_to_cards(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
) -> None:
    """Set pp_*_period on cards from precomputed rows when available."""
    mlbam_ids = sorted(
        {int(c["mlbam_id"]) for c in cards if c.get("mlbam_id") is not None}
    )
    for card in cards:
        card["pp_bat_period"] = 0.0
        card["pp_sp_period"] = 0.0
        card["pp_rp_period"] = 0.0

    if not season_has_precomputed_rows(conn, season=season):
        return

    by_id = fetch_period_bulk(conn, season=season, mlbam_ids=mlbam_ids)
    for card in cards:
        mid = card.get("mlbam_id")
        if mid is None:
            continue
        row = by_id.get(int(mid))
        if not row:
            continue
        card["pp_bat_period"] = row["pp_bat_period"]
        card["pp_sp_period"] = row["pp_sp_period"]
        card["pp_rp_period"] = row["pp_rp_period"]


def delete_season_rows(conn: Any, *, season: int) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "delete from public.player_rolling_pp_period where season = %s",
            (season,),
        )
        deleted = cur.rowcount
    conn.commit()
    return deleted


def upsert_period_rows(
    conn: Any,
    *,
    season: int,
    rows: list[tuple[int, int | None, float, float, float]],
    computed_at: str,
) -> int:
    if not rows:
        return 0
    payload = [
        (season, mlbam_id, team_id, bat, sp, rp, computed_at)
        for mlbam_id, team_id, bat, sp, rp in rows
    ]
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(
            cur,
            """
            insert into public.player_rolling_pp_period (
              season,
              mlbam_id,
              mlb_team_id,
              pp_bat_period,
              pp_sp_period,
              pp_rp_period,
              computed_at
            ) values %s
            on conflict (season, mlbam_id) do update set
              mlb_team_id = excluded.mlb_team_id,
              pp_bat_period = excluded.pp_bat_period,
              pp_sp_period = excluded.pp_sp_period,
              pp_rp_period = excluded.pp_rp_period,
              computed_at = excluded.computed_at
            """,
            payload,
            page_size=500,
        )
    conn.commit()
    return len(payload)
