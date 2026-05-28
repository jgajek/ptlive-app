"""Bullpen and matchup snapshot for today's probable slate."""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from ptlive.api import mlb_services
from ptlive.odds_api.pp_compute import pitcher_win_probability
from ptlive.player_names import join_lookup_name
from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.mlb_api import MlbStatsClient
from ptlive.roster.probable_matchups import (
    _pitch_hand_code,
    _team_abbr_from_game_slot,
    opp_sp_season_summary,
    pitch_hand_by_mlbam,
    resolve_probable_slate,
    season_pitching_by_mlbam,
)


def _standings_by_team_id(cfg: AppConfig, *, season: int) -> dict[int, dict[str, Any]]:
    with pg.connection(cfg) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select mlb_team_id, abbreviation, name from teams where season = %s",
                (season,),
            )
            teams_by_id = {
                int(r[0]): {"abbreviation": r[1], "name": r[2]}
                for r in cur.fetchall()
            }
    if not teams_by_id:
        teams_by_id = mlb_services.fetch_mlb_teams_by_id(season)

    raw = mlb_services.fetch_standings(season, teams_by_id)
    out: dict[int, dict[str, Any]] = {}
    for league in raw.get("leagues") or []:
        for div in league.get("divisions") or []:
            for team in div.get("teams") or []:
                tid = team.get("mlb_team_id")
                if tid is not None:
                    out[int(tid)] = team
    return out


def _streak_label(team_row: dict[str, Any]) -> str | None:
    code = team_row.get("streakCode")
    if code:
        return str(code)
    streak = team_row.get("streak") or {}
    num = streak.get("streakNumber")
    if num is None:
        return None
    stype = str(streak.get("streakType") or "").lower()
    letter = "W" if stype.startswith("w") else "L"
    return f"{letter}{num}"


def _runs_per_game(team_row: dict[str, Any], *, allowed: bool) -> float | None:
    gp = int(team_row.get("gamesPlayed") or 0)
    if gp <= 0:
        return None
    runs = team_row.get("runsAllowed") if allowed else team_row.get("runsScored")
    if runs is None:
        return None
    return round(int(runs) / gp, 2)


def _team_standings_fields(team_row: dict[str, Any]) -> dict[str, Any]:
    wins = int(team_row.get("wins") or 0)
    losses = int(team_row.get("losses") or 0)
    return {
        "wins": wins,
        "losses": losses,
        "record": f"{wins}-{losses}",
        "streak": _streak_label(team_row),
        "runs_per_game": _runs_per_game(team_row, allowed=False),
        "runs_allowed_per_game": _runs_per_game(team_row, allowed=True),
    }


def _probable_pitcher_summary(
    prob: dict[str, Any],
    *,
    season_pitching: dict[int, dict[str, Any]],
    hand_by_mlbam: dict[int, str | None],
) -> dict[str, Any] | None:
    pid = prob.get("id")
    if pid is None:
        return None
    name = str(prob.get("fullName") or "").strip() or None
    hand = hand_by_mlbam.get(int(pid)) or _pitch_hand_code(prob)
    return {
        "mlbam_id": int(pid),
        "name": name,
        "pitch_hand": hand,
        "season": opp_sp_season_summary(season_pitching.get(int(pid))),
    }


def _pitches_on_date(
    recent_by_id: dict[int, list[dict[str, Any]]],
    pid: int,
    day_iso: str,
) -> int | None:
    for row in recent_by_id.get(pid, []):
        if row["game_date"] == day_iso:
            return int(row["pitches"])
    return None


def _relief_pitchers_for_team(
    conn: Any,
    *,
    mlb_team_id: int,
    season: int,
    season_pitching: dict[int, dict[str, Any]],
    slate_day: date,
) -> list[dict[str, Any]]:
    day_yesterday = slate_day - timedelta(days=1)
    day_2_ago = slate_day - timedelta(days=2)
    day_3_ago = slate_day - timedelta(days=3)
    window_start = day_3_ago
    window_end = day_yesterday
    pitch_dates = {
        "yesterday": day_yesterday.isoformat(),
        "two_days_ago": day_2_ago.isoformat(),
        "three_days_ago": day_3_ago.isoformat(),
    }
    with conn.cursor() as cur:
        cur.execute(
            """
            select p.mlbam_id, p.full_name
            from player_roster_status r
            join players p on p.mlbam_id = r.mlbam_id
            where r.mlb_team_id = %s
              and r.is_on_active_roster = true
              and (
                r.roster_position_abbr = 'P'
                or p.primary_position_abbr = 'P'
              )
            order by p.full_name
            """,
            (mlb_team_id,),
        )
        roster = cur.fetchall()

        cur.execute(
            """
            select mlbam_id, game_date, pitching
            from player_game_lines
            where mlb_team_id = %s
              and season = %s
              and game_date >= %s
              and game_date <= %s
              and pitching is not null
            order by mlbam_id, game_date desc
            """,
            (mlb_team_id, season, window_start, window_end),
        )
        recent_rows = cur.fetchall()

    recent_by_id: dict[int, list[dict[str, Any]]] = {}
    for mlbam_id, game_date, pitching in recent_rows:
        if not pitching:
            continue
        # Count all outings (including openers with gamesStarted) for workload.
        pid = int(mlbam_id)
        pitches = int(pitching.get("pitchesThrown") or pitching.get("numberOfPitches") or 0)
        recent_by_id.setdefault(pid, []).append(
            {
                "game_date": game_date.isoformat()
                if hasattr(game_date, "isoformat")
                else str(game_date),
                "pitches": pitches,
                "ip": str(pitching.get("inningsPitched") or "0"),
            }
        )

    relievers: list[dict[str, Any]] = []
    for mlbam_id, full_name in roster:
        pid = int(mlbam_id)
        line = season_pitching.get(pid)
        if not line:
            continue
        gs = int(line.get("gs") or 0)
        g = int(line.get("g") or 0)
        if gs >= g and g > 0:
            continue

        p_yesterday = _pitches_on_date(
            recent_by_id, pid, pitch_dates["yesterday"]
        )
        p_2 = _pitches_on_date(recent_by_id, pid, pitch_dates["two_days_ago"])
        p_3 = _pitches_on_date(recent_by_id, pid, pitch_dates["three_days_ago"])
        relievers.append(
            {
                "mlbam_id": pid,
                "name": str(full_name or ""),
                "season": {
                    "fip": line.get("fip"),
                    "gs": line.get("gs"),
                    "g": line.get("g"),
                    "ip": line.get("ip"),
                    "w": line.get("w"),
                    "l": line.get("l"),
                    "sv": line.get("sv"),
                    "bs": line.get("bs"),
                    "hld": line.get("hld"),
                    "k9": line.get("k9"),
                    "bb9": line.get("bb9"),
                    "hr9": line.get("hr9"),
                },
                "pitches": {
                    "yesterday": p_yesterday,
                    "two_days_ago": p_2,
                    "three_days_ago": p_3,
                },
            }
        )

    relievers.sort(
        key=lambda r: (
            -(r["season"].get("sv") or 0),
            -(r["season"].get("hld") or 0),
            r["name"],
        )
    )
    return relievers


def _fetch_sp_win_prob_by_player_key(
    conn: Any, prop_date: date
) -> dict[str, float]:
    """Player name lookup key -> P(win) from Odds API SP props (0–1)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            select player_name, lines
            from public.odds_api_player_props
            where prop_date = %s
              and role = 'SP'
            """,
            (prop_date,),
        )
        rows = cur.fetchall()

    by_key: dict[str, float] = {}
    for player_name, lines in rows:
        if not lines:
            continue
        if not isinstance(lines, dict):
            lines = json.loads(lines)
        prob = pitcher_win_probability(lines)
        if prob is None:
            continue
        key = join_lookup_name(player_name)
        if not key:
            continue
        prev = by_key.get(key)
        if prev is None or prob > prev:
            by_key[key] = prob
    return by_key


def _probable_sp_win_pct(
    prob: dict[str, Any], *, win_by_key: dict[str, float]
) -> float | None:
    name = str(prob.get("fullName") or "").strip()
    if not name:
        return None
    key = join_lookup_name(name)
    p = win_by_key.get(key) if key else None
    if p is None:
        return None
    return round(p * 100.0, 1)


def _bullpens_sort_key(row: dict[str, Any]) -> tuple:
    earn_w = row.get("probable_sp_earn_win_pct")
    if earn_w is None:
        return (1, 0.0, row.get("abbreviation") or "")
    return (0, -float(earn_w), row.get("abbreviation") or "")


def _teams_from_slate_games(
    games: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Team abbreviation -> slate matchup context for that club."""
    by_abbr: dict[str, dict[str, Any]] = {}

    for game in games:
        teams = game.get("teams") or {}
        away = teams.get("away") or {}
        home = teams.get("home") or {}
        away_abbr = _team_abbr_from_game_slot(away)
        home_abbr = _team_abbr_from_game_slot(home)
        if not away_abbr or not home_abbr:
            continue
        game_time = game.get("gameDate") or ""
        status = (game.get("status") or {}).get("detailedState") or ""
        game_pk = int(game["gamePk"])

        pairs = (
            (
                away_abbr,
                away,
                home_abbr,
                home,
                f"@ {home_abbr}",
                "away",
            ),
            (
                home_abbr,
                home,
                away_abbr,
                away,
                f"vs {away_abbr}",
                "home",
            ),
        )
        for team_abbr, team_slot, opp_abbr, opp_slot, matchup, side in pairs:
            existing = by_abbr.get(team_abbr)
            if existing and (existing.get("game_time_utc") or "") <= game_time:
                continue
            by_abbr[team_abbr] = {
                "abbreviation": team_abbr,
                "mlb_team_id": int((team_slot.get("team") or {})["id"]),
                "opponent_mlb_team_id": int((opp_slot.get("team") or {})["id"]),
                "opponent_abbr": opp_abbr,
                "matchup": matchup,
                "side": side,
                "game_pk": game_pk,
                "game_time_utc": game_time,
                "game_status": status,
                "probable": team_slot.get("probablePitcher") or {},
                "opponent_probable": opp_slot.get("probablePitcher") or {},
            }
    return by_abbr


def list_bullpens(
    cfg: AppConfig,
    *,
    game_date: date | None = None,
    season: int | None = None,
) -> dict[str, Any]:
    yr = season or cfg.mlb_season
    client = MlbStatsClient(cache_dir=cfg.mlb_cache_dir, delay_s=0.2)

    if game_date is not None:
        day = game_date
        from ptlive.roster.probable_matchups import schedule_games_with_probables

        games = schedule_games_with_probables(client, date_iso=day.isoformat())
    else:
        day, games = resolve_probable_slate(cfg, client=client)

    standings = _standings_by_team_id(cfg, season=yr)
    slate_teams = _teams_from_slate_games(games)

    probable_ids: list[int] = []
    for ctx in slate_teams.values():
        for key in ("probable", "opponent_probable"):
            prob = ctx.get(key) or {}
            pid = prob.get("id")
            if pid is not None:
                probable_ids.append(int(pid))

    with pg.connection(cfg) as conn:
        season_pitching = season_pitching_by_mlbam(conn, season=yr)
        hand_by_mlbam = pitch_hand_by_mlbam(conn, probable_ids)
        pitch_count_dates = {
            "yesterday": (day - timedelta(days=1)).isoformat(),
            "two_days_ago": (day - timedelta(days=2)).isoformat(),
            "three_days_ago": (day - timedelta(days=3)).isoformat(),
        }
        win_by_key = _fetch_sp_win_prob_by_player_key(conn, day)

        team_rows: list[dict[str, Any]] = []
        for abbr in slate_teams.keys():
            ctx = slate_teams[abbr]
            tid = int(ctx["mlb_team_id"])
            opp_tid = int(ctx["opponent_mlb_team_id"])
            st = standings.get(tid) or {}
            opp_st = standings.get(opp_tid) or {}
            team_fields = _team_standings_fields(st)
            opp_fields = _team_standings_fields(opp_st)

            team_rows.append(
                {
                    "mlb_team_id": tid,
                    "abbreviation": abbr,
                    "name": st.get("name") or abbr,
                    **team_fields,
                    "matchup": ctx["matchup"],
                    "opponent_abbr": ctx["opponent_abbr"],
                    "opponent_record": opp_fields["record"],
                    "opponent_runs_per_game": opp_fields["runs_per_game"],
                    "opponent_runs_allowed_per_game": opp_fields["runs_allowed_per_game"],
                    "opponent_streak": opp_fields["streak"],
                    "game_status": ctx.get("game_status"),
                    "probable_sp": _probable_pitcher_summary(
                        ctx.get("probable") or {},
                        season_pitching=season_pitching,
                        hand_by_mlbam=hand_by_mlbam,
                    ),
                    "probable_sp_earn_win_pct": _probable_sp_win_pct(
                        ctx.get("probable") or {},
                        win_by_key=win_by_key,
                    ),
                    "opponent_probable_sp": _probable_pitcher_summary(
                        ctx.get("opponent_probable") or {},
                        season_pitching=season_pitching,
                        hand_by_mlbam=hand_by_mlbam,
                    ),
                    "relievers": _relief_pitchers_for_team(
                        conn,
                        mlb_team_id=tid,
                        season=yr,
                        season_pitching=season_pitching,
                        slate_day=day,
                    ),
                }
            )

        team_rows.sort(key=_bullpens_sort_key)

    return {
        "game_date": day.isoformat(),
        "season": yr,
        "schedule_games": len(games),
        "team_count": len(team_rows),
        "pitch_count_dates": pitch_count_dates,
        "teams": team_rows,
    }
