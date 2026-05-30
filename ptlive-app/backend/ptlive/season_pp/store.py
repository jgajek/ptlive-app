"""Postgres storage for precomputed season PP summaries."""

from __future__ import annotations

from typing import Any

import psycopg2.extras

VIEWS: tuple[str, ...] = ("hitter", "sp", "rp")


def _summary_from_row(row: tuple[Any, ...]) -> dict[str, Any]:
    (
        mean_pp,
        median_pp,
        max_pp,
        total_pp,
        pp_per_game,
        qualified_games,
    ) = row
    return {
        "mean_pp": float(mean_pp) if mean_pp is not None else None,
        "median_pp": float(median_pp) if median_pp is not None else None,
        "max_pp": float(max_pp) if max_pp is not None else None,
        "total_pp": float(total_pp) if total_pp is not None else None,
        "pp_per_game": float(pp_per_game) if pp_per_game is not None else None,
        "qualified_games": int(qualified_games or 0),
    }


def season_has_precomputed_rows(conn: Any, *, season: int) -> bool:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select exists(
                  select 1
                  from public.player_season_pp_summaries
                  where season = %s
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
                from public.player_season_pp_summaries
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


def fetch_summaries_bulk(
    conn: Any,
    *,
    season: int,
    mlbam_ids: list[int],
) -> dict[tuple[int, str], dict[str, Any]]:
    """Return {(mlbam_id, view): summary_dict} for precomputed rows."""
    if not mlbam_ids:
        return {}
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select
                  mlbam_id,
                  view,
                  mean_pp,
                  median_pp,
                  max_pp,
                  total_pp,
                  pp_per_game,
                  qualified_games
                from public.player_season_pp_summaries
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
    out: dict[tuple[int, str], dict[str, Any]] = {}
    for mlbam_id, view, *summary_cols in rows:
        out[(int(mlbam_id), str(view))] = _summary_from_row(tuple(summary_cols))
    return out


def delete_season_rows(conn: Any, *, season: int) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "delete from public.player_season_pp_summaries where season = %s",
            (season,),
        )
        deleted = cur.rowcount
    conn.commit()
    return deleted


def upsert_summary_rows(
    conn: Any,
    *,
    season: int,
    rows: list[tuple[Any, ...]],
    computed_at: str,
) -> int:
    if not rows:
        return 0

    payload: list[tuple[Any, ...]] = []
    for mlbam_id, view, summary in rows:
        payload.append(
            (
                season,
                int(mlbam_id),
                view,
                summary.get("mean_pp"),
                summary.get("median_pp"),
                summary.get("max_pp"),
                summary.get("total_pp"),
                summary.get("pp_per_game"),
                int(summary.get("qualified_games") or 0),
                computed_at,
            )
        )

    with conn.cursor() as cur:
        psycopg2.extras.execute_values(
            cur,
            """
            insert into public.player_season_pp_summaries (
              season,
              mlbam_id,
              view,
              mean_pp,
              median_pp,
              max_pp,
              total_pp,
              pp_per_game,
              qualified_games,
              computed_at
            ) values %s
            on conflict (season, mlbam_id, view) do update set
              mean_pp = excluded.mean_pp,
              median_pp = excluded.median_pp,
              max_pp = excluded.max_pp,
              total_pp = excluded.total_pp,
              pp_per_game = excluded.pp_per_game,
              qualified_games = excluded.qualified_games,
              computed_at = excluded.computed_at
            """,
            payload,
            page_size=500,
        )
    conn.commit()
    return len(payload)
