"""Postgres helpers for player_id_crosswalk."""

from __future__ import annotations

from typing import Any

import psycopg2.extras

from ptlive.sync.crosswalk_fetch import CrosswalkRow


def _iso_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


def refresh_chadwick_rows(conn: Any, pairs: list[CrosswalkRow]) -> int:
    now = _iso_now()
    with conn.cursor() as cur:
        cur.execute("delete from player_id_crosswalk where source = 'chadwick'")
        if pairs:
            rows = [
                (p.brefid, p.mlbam_id, p.name_first, p.name_last, p.source, now)
                for p in pairs
            ]
            psycopg2.extras.execute_values(
                cur,
                """
                insert into player_id_crosswalk (
                  brefid, mlbam_id, name_first, name_last, source, refreshed_at
                ) values %s
                """,
                rows,
                page_size=500,
            )
    conn.commit()
    return len(pairs)


def clear_manual_rows(conn: Any) -> int:
    with conn.cursor() as cur:
        cur.execute("delete from player_id_crosswalk where source = 'manual'")
        n = cur.rowcount
    conn.commit()
    return n


def load_crosswalk_manual_rows(conn: Any) -> list[CrosswalkRow]:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select brefid, mlbam_id
                from public.player_id_crosswalk_manual
                """
            )
            rows = cur.fetchall()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return []
            raise
    return [
        CrosswalkRow(
            brefid=str(brefid),
            mlbam_id=int(mlbam_id),
            name_first=None,
            name_last=None,
            source="manual",
        )
        for brefid, mlbam_id in rows
    ]


def upsert_manual_rows(conn: Any, pairs: list[CrosswalkRow]) -> int:
    if not pairs:
        return 0
    now = _iso_now()
    rows = [
        (p.brefid, p.mlbam_id, p.name_first, p.name_last, "manual", now) for p in pairs
    ]
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(
            cur,
            """
            insert into player_id_crosswalk (
              brefid, mlbam_id, name_first, name_last, source, refreshed_at
            ) values %s
            on conflict (brefid) do update set
              mlbam_id = excluded.mlbam_id,
              name_first = excluded.name_first,
              name_last = excluded.name_last,
              source = excluded.source,
              refreshed_at = excluded.refreshed_at
            where player_id_crosswalk.source = 'manual'
            """,
            rows,
            page_size=200,
        )
        n = cur.rowcount
    conn.commit()
    return n


def ensure_players_from_crosswalk(conn: Any) -> int:
    """Insert stub ``players`` rows for crosswalk MLBAM ids not yet in hub."""
    with conn.cursor() as cur:
        cur.execute(
            """
            insert into players (mlbam_id, full_name)
            select x.mlbam_id,
              coalesce(
                nullif(trim(concat_ws(' ', x.name_first, x.name_last)), ''),
                'MLBAM ' || x.mlbam_id::text
              )
            from player_id_crosswalk x
            where not exists (
              select 1 from players p where p.mlbam_id = x.mlbam_id
            )
            on conflict (mlbam_id) do nothing
            """
        )
        n = cur.rowcount
    conn.commit()
    return n


def crosswalk_summary(conn: Any, *, season: int) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select source, count(*)::int, max(refreshed_at)
            from player_id_crosswalk
            group by source
            """
        )
        by_source: dict[str, dict[str, Any]] = {}
        last_refreshed = None
        for source, cnt, refreshed in cur.fetchall():
            by_source[str(source)] = {"rows": int(cnt)}
            if refreshed is not None:
                ts = refreshed.isoformat() if hasattr(refreshed, "isoformat") else str(refreshed)
                if last_refreshed is None or ts > last_refreshed:
                    last_refreshed = ts

        cur.execute(
            """
            select count(*) from pt_cards
            where season = %s and brefid is not null
            """,
            (season,),
        )
        cards_with_brefid = int(cur.fetchone()[0])

        cur.execute(
            """
            select count(*) from pt_cards c
            where c.season = %s
              and c.brefid is not null
              and exists (
                select 1 from player_id_crosswalk x where x.brefid = c.brefid
              )
            """,
            (season,),
        )
        cards_linked = int(cur.fetchone()[0])

        cur.execute(
            """
            select count(distinct c.brefid) from pt_cards c
            where c.season = %s
              and c.brefid is not null
              and not exists (
                select 1 from player_id_crosswalk x where x.brefid = c.brefid
              )
            """,
            (season,),
        )
        brefs_missing = int(cur.fetchone()[0])

    return {
        "chadwick_rows": by_source.get("chadwick", {}).get("rows", 0),
        "manual_rows": by_source.get("manual", {}).get("rows", 0),
        "last_refreshed_at": last_refreshed,
        "cards_with_brefid": cards_with_brefid,
        "cards_linked": cards_linked,
        "brefs_missing_crosswalk": brefs_missing,
    }
