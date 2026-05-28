"""Postgres helpers for thebatx_player_crosswalk."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import psycopg2.extras


@dataclass(frozen=True)
class TheBatxCrosswalkRow:
    thebat_player_id: int
    mlbam_id: int
    player_name: str
    team_abbr: str | None
    brefid: str | None
    source: str


def replace_all_rows(conn: Any, rows: list[TheBatxCrosswalkRow]) -> int:
    with conn.cursor() as cur:
        cur.execute("delete from thebatx_player_crosswalk")
        if rows:
            psycopg2.extras.execute_values(
                cur,
                """
                insert into thebatx_player_crosswalk (
                  thebat_player_id, mlbam_id, player_name, team_abbr, brefid, source
                ) values %s
                """,
                [
                    (
                        r.thebat_player_id,
                        r.mlbam_id,
                        r.player_name,
                        r.team_abbr,
                        r.brefid,
                        r.source,
                    )
                    for r in rows
                ],
                page_size=500,
            )
    conn.commit()
    return len(rows)


def thebatx_crosswalk_summary(conn: Any) -> dict[str, Any]:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select count(distinct thebat_player_id) from (
                  select thebat_player_id from thebatx_active_hitter_projections
                  union
                  select thebat_player_id from thebatx_active_sp_projections
                ) u
                """
            )
            active_thebat_players = int(cur.fetchone()[0])

            cur.execute("select count(*) from thebatx_player_crosswalk")
            mapped = int(cur.fetchone()[0])

            cur.execute(
                """
                select source, count(*)::int from thebatx_player_crosswalk
                group by source
                """
            )
            by_source = {str(src): int(n) for src, n in cur.fetchall()}

            cur.execute(
                """
                select count(*) from thebatx_player_crosswalk x
                where exists (
                  select 1 from pt_cards c
                  join player_id_crosswalk p on p.brefid = c.brefid
                  where p.mlbam_id = x.mlbam_id and c.season = (
                    select max(season) from thebatx_imports where superseded_at is null
                  )
                )
                """
            )
            with_pt_card = int(cur.fetchone()[0])

            cur.execute("select max(refreshed_at) from thebatx_player_crosswalk")
            refreshed = cur.fetchone()[0]
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {"table_missing": True}
            raise

    ts = None
    if refreshed is not None and hasattr(refreshed, "isoformat"):
        ts = refreshed.isoformat()

    unmapped = max(0, active_thebat_players - mapped)
    return {
        "active_thebat_players": active_thebat_players,
        "mapped": mapped,
        "unmapped": unmapped,
        "with_pt_card": with_pt_card,
        "by_source": by_source,
        "last_refreshed_at": ts,
        "pct_mapped": round(100.0 * mapped / active_thebat_players, 1)
        if active_thebat_players
        else None,
    }
