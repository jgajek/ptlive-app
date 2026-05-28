"""Postgres reads for team roster, transactions, and season stat lines."""

from __future__ import annotations

from typing import Any

from ptlive.api.stats_agg import (
    finalize_batting,
    finalize_pitching,
    merge_batting,
    merge_pitching,
)
from ptlive.api import mlb_services
from ptlive.db import pg
from ptlive.config import AppConfig


def fetch_teams_by_id(conn: Any) -> dict[int, dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select mlb_team_id, abbreviation, name, team_name, location_name,
                   league_id, division_id, season
            from teams
            order by abbreviation
            """
        )
        cols = [d[0] for d in cur.description]
        return {row[0]: dict(zip(cols, row, strict=True)) for row in cur.fetchall()}


def fetch_team(conn: Any, mlb_team_id: int) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            select mlb_team_id, abbreviation, name, team_name, location_name,
                   league_id, division_id, season
            from teams where mlb_team_id = %s
            """,
            (mlb_team_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        cols = [d[0] for d in cur.description]
        return dict(zip(cols, row, strict=True))


def fetch_roster(conn: Any, mlb_team_id: int) -> list[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select
              p.mlbam_id,
              p.full_name,
              p.primary_position_abbr,
              p.brefid,
              p.bat_side,
              p.pitch_hand,
              r.jersey_number,
              r.roster_position_abbr,
              r.roster_status_code,
              r.roster_status_description,
              r.injury_note,
              r.is_on_injured_list,
              r.is_on_active_roster,
              r.status_date
            from player_roster_status r
            join players p on p.mlbam_id = r.mlbam_id
            where r.mlb_team_id = %s
            order by
              r.is_on_injured_list desc,
              r.is_on_active_roster desc,
              r.roster_position_abbr nulls last,
              p.full_name
            """,
            (mlb_team_id,),
        )
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]


def fetch_transactions(
    conn: Any, mlb_team_id: int, *, limit: int = 25
) -> list[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select
              t.transaction_id,
              t.transaction_date,
              t.effective_date,
              t.type_code,
              t.type_desc,
              t.description,
              t.mlbam_id,
              p.full_name as player_name,
              ft.abbreviation as from_team_abbr,
              tt.abbreviation as to_team_abbr
            from transactions t
            left join players p on p.mlbam_id = t.mlbam_id
            left join teams ft on ft.mlb_team_id = t.from_team_id
            left join teams tt on tt.mlb_team_id = t.to_team_id
            where t.from_team_id = %s or t.to_team_id = %s
            order by t.transaction_date desc, t.transaction_id desc
            limit %s
            """,
            (mlb_team_id, mlb_team_id, limit),
        )
        cols = [d[0] for d in cur.description]
        rows = []
        for row in cur.fetchall():
            d = dict(zip(cols, row, strict=True))
            for k in ("transaction_date", "effective_date"):
                if d.get(k) is not None:
                    d[k] = d[k].isoformat()
            rows.append(d)
        return rows


def fetch_roster_season_stats(
    conn: Any, mlb_team_id: int, season: int
) -> dict[int, dict[str, Any]]:
    batting_acc: dict[int, dict[str, Any]] = {}
    pitching_acc: dict[int, dict[str, Any]] = {}
    with conn.cursor() as cur:
        cur.execute(
            """
            select mlbam_id, batting, pitching
            from player_game_lines
            where mlb_team_id = %s and season = %s
            """,
            (mlb_team_id, season),
        )
        for mlbam_id, batting, pitching in cur.fetchall():
            if batting:
                batting_acc[mlbam_id] = merge_batting(batting_acc.get(mlbam_id), batting)
            if pitching:
                pitching_acc[mlbam_id] = merge_pitching(
                    pitching_acc.get(mlbam_id), pitching
                )

    out: dict[int, dict[str, Any]] = {}
    for mlbam_id, acc in batting_acc.items():
        out.setdefault(mlbam_id, {})["batting"] = finalize_batting(acc)
    for mlbam_id, acc in pitching_acc.items():
        out.setdefault(mlbam_id, {})["pitching"] = finalize_pitching(acc)
    return out


def attach_roster_stats(
    roster: list[dict[str, Any]], stats_by_player: dict[int, dict[str, Any]]
) -> list[dict[str, Any]]:
    enriched = []
    for row in roster:
        pid = row["mlbam_id"]
        st = stats_by_player.get(pid, {})
        enriched.append(
            {
                **row,
                "batting": st.get("batting"),
                "pitching": st.get("pitching"),
                "status_date": (
                    row["status_date"].isoformat()
                    if row.get("status_date") is not None
                    else None
                ),
            }
        )
    return enriched


def load_team_detail(cfg: AppConfig, mlb_team_id: int) -> dict[str, Any] | None:
    with pg.connection(cfg) as conn:
        team = fetch_team(conn, mlb_team_id)
        hub_synced = team is not None
        if not team:
            team = mlb_services.fetch_mlb_team(mlb_team_id, cfg.mlb_season)
        if not team:
            return None
        season = team.get("season") or cfg.mlb_season
        roster = fetch_roster(conn, mlb_team_id)
        stats = fetch_roster_season_stats(conn, mlb_team_id, season)
        roster = attach_roster_stats(roster, stats)
        from ptlive.api.team_roster_enrich import enrich_team_roster

        roster = enrich_team_roster(
            conn, roster, season=season, mlb_team_id=mlb_team_id
        )
        transactions = fetch_transactions(conn, mlb_team_id)
        return {
            "team": team,
            "roster": roster,
            "transactions": transactions,
            "hub_synced": hub_synced,
        }
