"""Resolve a player's current MLB team for live boxscore linking.

PT card exports (franchise / team_name) are OOTP metadata and must not drive
team assignment in the app. Use the latest synced boxscore appearance, then
MLB roster sync as fallback.
"""

from __future__ import annotations

from typing import Any

# Latest team from synced boxscores; falls back to MLB roster sync.
LIVE_TEAM_LATERAL_JOIN = """
left join lateral (
  select case lower(pgl.team_side)
    when 'home' then g.home_team_id
    else g.away_team_id
  end as mlb_team_id
  from public.player_game_lines pgl
  join public.games g on g.game_pk = pgl.game_pk
  where pgl.mlbam_id = x.mlbam_id
    and pgl.season = c.season
  order by pgl.game_date desc, pgl.game_pk desc
  limit 1
) live_team on x.mlbam_id is not null
"""

LIVE_MLB_TEAM_ID_EXPR = "coalesce(live_team.mlb_team_id, r.mlb_team_id)"

# Back-compat alias for card queries.
_LIVE_TEAM_LATERAL_CARD = LIVE_TEAM_LATERAL_JOIN


def resolve_live_mlb_team_id(
    conn: Any,
    *,
    season: int,
    mlbam_id: int,
    roster_team_id: int | None = None,
) -> int | None:
    """Prefer the team from the player's most recent boxscore line."""
    with conn.cursor() as cur:
        cur.execute(
            """
            select case lower(pgl.team_side)
              when 'home' then g.home_team_id
              else g.away_team_id
            end
            from public.player_game_lines pgl
            join public.games g on g.game_pk = pgl.game_pk
            where pgl.mlbam_id = %s
              and pgl.season = %s
            order by pgl.game_date desc, pgl.game_pk desc
            limit 1
            """,
            (mlbam_id, season),
        )
        row = cur.fetchone()
        if row and row[0] is not None:
            return int(row[0])
    return int(roster_team_id) if roster_team_id is not None else None
