"""Team run production / run prevention profile for Team detail."""

from __future__ import annotations

from typing import Any

from ptlive.api.mlb_services import fetch_standings
from ptlive.api.team_ranks import _rank_values

RANK_TOTAL = 30


def _flatten_standings_teams(standings: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for league in standings.get("leagues") or []:
        for division in league.get("divisions") or []:
            rows.extend(division.get("teams") or [])
    return rows


def _runs_per_game(row: dict[str, Any], *, allowed: bool) -> float | None:
    gp = int(row.get("gamesPlayed") or 0)
    if gp <= 0:
        return None
    runs = row.get("runsAllowed") if allowed else row.get("runsScored")
    if runs is None:
        return None
    return round(int(runs) / gp, 2)


def _run_differential(row: dict[str, Any]) -> int | None:
    rs = row.get("runsScored")
    ra = row.get("runsAllowed")
    if rs is None or ra is None:
        return None
    return int(rs) - int(ra)


def _float_stat(stats: dict[str, Any] | None, key: str) -> float | None:
    if not stats:
        return None
    raw = stats.get(key)
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _streak_label(row: dict[str, Any]) -> str | None:
    code = row.get("streakCode")
    if code:
        return str(code)
    streak = row.get("streak") or {}
    num = streak.get("streakNumber")
    if num is None:
        return None
    stype = str(streak.get("streakType") or "").lower()
    letter = "W" if stype.startswith("w") else "L"
    return f"{letter}{num}"


def build_team_standings_snapshot(
    teams_by_id: dict[int, dict[str, Any]],
    season: int,
    mlb_team_id: int,
) -> dict[str, Any]:
    standings = fetch_standings(season, teams_by_id)
    empty: dict[str, Any] = {
        "division_rank": None,
        "wins": None,
        "losses": None,
        "record": None,
        "winning_percentage": None,
        "streak": None,
    }
    for row in _flatten_standings_teams(standings):
        tid = row.get("mlb_team_id")
        if tid is None or int(tid) != mlb_team_id:
            continue
        wins = row.get("wins")
        losses = row.get("losses")
        record = None
        if wins is not None and losses is not None:
            record = f"{int(wins)}-{int(losses)}"
        return {
            "division_rank": row.get("divisionRank"),
            "wins": int(wins) if wins is not None else None,
            "losses": int(losses) if losses is not None else None,
            "record": record,
            "winning_percentage": row.get("winningPercentage"),
            "streak": _streak_label(row),
        }
    return empty


def fetch_savant_team_stats_by_role(
    conn: Any, *, season: int
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]], bool]:
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                select mlb_team_id, role, stats
                from public.savant_team_stats
                where season = %s
                """,
                (season,),
            )
            batters: dict[int, dict[str, Any]] = {}
            pitchers: dict[int, dict[str, Any]] = {}
            for mlb_team_id, role, stats in cur.fetchall():
                if not isinstance(stats, dict):
                    continue
                tid = int(mlb_team_id)
                if role == "batter":
                    batters[tid] = stats
                elif role == "pitcher":
                    pitchers[tid] = stats
            return batters, pitchers, True
    except Exception as exc:
        if getattr(exc, "pgcode", None) == "42P01":
            conn.rollback()
            return {}, {}, False
        raise


def _build_standings_ranks(
    standings_rows: list[dict[str, Any]],
) -> dict[str, dict[int, int]]:
    rs_pg: dict[int, float | None] = {}
    ra_pg: dict[int, float | None] = {}
    rd: dict[int, float | None] = {}
    for row in standings_rows:
        tid = row.get("mlb_team_id")
        if tid is None:
            continue
        tid = int(tid)
        rs_pg[tid] = _runs_per_game(row, allowed=False)
        ra_pg[tid] = _runs_per_game(row, allowed=True)
        diff = _run_differential(row)
        rd[tid] = float(diff) if diff is not None else None
    return {
        "runs_per_game": _rank_values(rs_pg, higher_is_better=True),
        "runs_allowed_per_game": _rank_values(ra_pg, higher_is_better=False),
        "run_differential": _rank_values(rd, higher_is_better=True),
    }


def _build_savant_ranks(
    batters: dict[int, dict[str, Any]],
    pitchers: dict[int, dict[str, Any]],
) -> dict[str, dict[int, int]]:
    xwoba: dict[int, float | None] = {}
    woba: dict[int, float | None] = {}
    for tid, stats in batters.items():
        xwoba[tid] = _float_stat(stats, "est_woba")
        woba[tid] = _float_stat(stats, "woba")

    xwoba_against: dict[int, float | None] = {}
    woba_against: dict[int, float | None] = {}
    for tid, stats in pitchers.items():
        xwoba_against[tid] = _float_stat(stats, "est_woba")
        woba_against[tid] = _float_stat(stats, "woba")

    return {
        "xwoba": _rank_values(xwoba, higher_is_better=True),
        "woba": _rank_values(woba, higher_is_better=True),
        "xwoba_against": _rank_values(xwoba_against, higher_is_better=False),
        "woba_against": _rank_values(woba_against, higher_is_better=False),
    }


def build_team_run_profile(
    conn: Any,
    *,
    mlb_team_id: int,
    season: int,
    teams_by_id: dict[int, dict[str, Any]],
    mlb_stats: dict[str, Any],
    stat_ranks: dict[str, dict[str, int]],
) -> dict[str, Any]:
    standings = fetch_standings(season, teams_by_id)
    standings_rows = _flatten_standings_teams(standings)
    standings_by_team = {
        int(r["mlb_team_id"]): r for r in standings_rows if r.get("mlb_team_id") is not None
    }
    team_row = standings_by_team.get(mlb_team_id, {})

    savant_batters, savant_pitchers, savant_synced = fetch_savant_team_stats_by_role(
        conn, season=season
    )
    standings_ranks = _build_standings_ranks(standings_rows)
    savant_ranks = _build_savant_ranks(savant_batters, savant_pitchers) if savant_synced else {}

    batter_savant = savant_batters.get(mlb_team_id)
    pitcher_savant = savant_pitchers.get(mlb_team_id)
    hit = mlb_stats.get("hitting") or {}
    pit = mlb_stats.get("pitching") or {}
    hit_ranks = stat_ranks.get("hitting") or {}
    pit_ranks = stat_ranks.get("pitching") or {}

    rs = team_row.get("runsScored")
    ra = team_row.get("runsAllowed")
    rd = _run_differential(team_row)

    def _rank(group: dict[int, int]) -> int | None:
        return group.get(mlb_team_id)

    production = {
        "runs_per_game": _runs_per_game(team_row, allowed=False),
        "runs_scored": int(rs) if rs is not None else None,
        "xwoba": _float_stat(batter_savant, "est_woba"),
        "woba": _float_stat(batter_savant, "woba"),
        "xba": _float_stat(batter_savant, "est_ba"),
        "xslg": _float_stat(batter_savant, "est_slg"),
        "ops": hit.get("ops"),
        "obp": hit.get("obp"),
        "avg": hit.get("avg"),
        "home_runs": hit.get("homeRuns"),
        "walks": hit.get("baseOnBalls"),
        "strikeouts": hit.get("strikeOuts"),
        "ranks": {
            "runs_per_game": _rank(standings_ranks.get("runs_per_game", {})),
            "runs_scored": hit_ranks.get("runs"),
            "xwoba": _rank(savant_ranks.get("xwoba", {})),
            "woba": _rank(savant_ranks.get("woba", {})),
            "ops": hit_ranks.get("ops"),
            "obp": hit_ranks.get("obp"),
            "avg": hit_ranks.get("avg"),
            "home_runs": hit_ranks.get("homeRuns"),
            "walks": hit_ranks.get("baseOnBalls"),
            "strikeouts": hit_ranks.get("strikeOuts"),
        },
    }

    prevention = {
        "runs_allowed_per_game": _runs_per_game(team_row, allowed=True),
        "runs_allowed": int(ra) if ra is not None else None,
        "xwoba_against": _float_stat(pitcher_savant, "est_woba"),
        "woba_against": _float_stat(pitcher_savant, "woba"),
        "xba_against": _float_stat(pitcher_savant, "est_ba"),
        "xslg_against": _float_stat(pitcher_savant, "est_slg"),
        "era": pit.get("era"),
        "whip": pit.get("whip"),
        "k_per_9": pit.get("strikeoutsPer9Inn"),
        "bb_per_9": pit.get("walksPer9Inn"),
        "hr_per_9": pit.get("homeRunsPer9"),
        "ranks": {
            "runs_allowed_per_game": _rank(standings_ranks.get("runs_allowed_per_game", {})),
            "runs_allowed": None,
            "xwoba_against": _rank(savant_ranks.get("xwoba_against", {})),
            "woba_against": _rank(savant_ranks.get("woba_against", {})),
            "era": pit_ranks.get("era"),
            "whip": pit_ranks.get("whip"),
            "k_per_9": pit_ranks.get("strikeoutsPer9Inn"),
            "bb_per_9": pit_ranks.get("walksPer9Inn"),
            "hr_per_9": pit_ranks.get("homeRunsPer9"),
        },
    }

    return {
        "rank_total": RANK_TOTAL,
        "savant_synced": savant_synced and bool(savant_batters or savant_pitchers),
        "run_differential": rd,
        "run_differential_rank": _rank(standings_ranks.get("run_differential", {})),
        "production": production,
        "prevention": prevention,
    }
