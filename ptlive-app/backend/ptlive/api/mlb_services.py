"""MLB Stats API helpers for standings and team season stats."""

from __future__ import annotations

import time
from typing import Any

from ptlive.mlb_api import MlbStatsClient

from ptlive.api.divisions import DIVISION_META, division_label
from ptlive.api.team_ranks import build_mlb_team_stat_ranks, ranks_for_team

_LEAGUE_IDS = (
    (103, "American League"),
    (104, "National League"),
)

_cache: dict[str, tuple[float, Any]] = {}
_CACHE_TTL_S = 900.0


def _cached(key: str, loader: Any) -> Any:
    now = time.monotonic()
    hit = _cache.get(key)
    if hit and now - hit[0] < _CACHE_TTL_S:
        return hit[1]
    value = loader()
    _cache[key] = (now, value)
    return value


def _mlb_client() -> MlbStatsClient:
    return MlbStatsClient(cache_dir=None, delay_s=0.15)


def _stat_group_payload(data: dict[str, Any]) -> dict[str, Any] | None:
    stats = data.get("stats") or []
    if not stats:
        return None
    splits = stats[0].get("splits") or []
    if not splits:
        return None
    return splits[0].get("stat") or {}


def fetch_mlb_teams_by_id(season: int) -> dict[int, dict[str, Any]]:
    """All MLB clubs for a season (cached). Used when Postgres ``teams`` is empty."""

    def load() -> dict[int, dict[str, Any]]:
        client = _mlb_client()
        data = client.get_json("/teams", {"season": season, "sportId": 1})
        out: dict[int, dict[str, Any]] = {}
        for t in data.get("teams") or []:
            tid = t.get("id")
            if tid is None:
                continue
            league = t.get("league") or {}
            division = t.get("division") or {}
            out[int(tid)] = {
                "mlb_team_id": int(tid),
                "abbreviation": t.get("abbreviation"),
                "name": t.get("name"),
                "team_name": t.get("teamName"),
                "location_name": t.get("locationName"),
                "team_code": t.get("teamCode"),
                "file_code": t.get("fileCode"),
                "league_id": int(league["id"]) if league.get("id") is not None else None,
                "division_id": int(division["id"])
                if division.get("id") is not None
                else None,
                "season": season,
            }
        return out

    return _cached(f"mlb_teams:{season}", load)


def fetch_mlb_team(mlb_team_id: int, season: int) -> dict[str, Any] | None:
    return fetch_mlb_teams_by_id(season).get(mlb_team_id)


def team_runs_per_game_by_team_id(season: int) -> dict[int, float]:
    """Team runs scored per game from cached MLB standings (same source as team detail)."""

    def load() -> dict[int, float]:
        teams_by_id = fetch_mlb_teams_by_id(season)
        standings = fetch_standings(season, teams_by_id)
        out: dict[int, float] = {}
        for league in standings.get("leagues") or []:
            for division in league.get("divisions") or []:
                for team in division.get("teams") or []:
                    tid = team.get("mlb_team_id")
                    if tid is None:
                        continue
                    gp = int(team.get("gamesPlayed") or 0)
                    if gp <= 0:
                        continue
                    rs = team.get("runsScored")
                    if rs is not None:
                        out[int(tid)] = round(int(rs) / gp, 2)
        return out

    return _cached(f"team_rpg:{season}", load)


def fetch_team_mlb_stats(mlb_team_id: int, season: int) -> dict[str, Any]:
    client = _mlb_client()

    def load() -> dict[str, Any]:
        raw = client.get_json(
            f"/teams/{mlb_team_id}/stats",
            {
                "season": season,
                "group": "hitting,pitching,fielding",
                "stats": "season",
            },
        )
        groups = raw.get("stats") or []
        out: dict[str, Any] = {}
        for g in groups:
            name = (g.get("group") or {}).get("displayName", "").lower()
            stat = _stat_group_payload({"stats": [g]})
            if not stat:
                continue
            if name == "hitting":
                out["hitting"] = _format_team_hitting(stat)
            elif name == "pitching":
                out["pitching"] = _format_team_pitching(stat)
            elif name == "fielding":
                out["fielding"] = _format_team_fielding(stat)
        return out

    return _cached(f"team_stats:{mlb_team_id}:{season}", load)


def fetch_team_stat_ranks(mlb_team_id: int, season: int) -> dict[str, dict[str, int]]:
    def load_all() -> dict[str, dict[int, dict[str, int]]]:
        client = _mlb_client()
        return build_mlb_team_stat_ranks(client, season)

    all_ranks = _cached(f"team_stat_ranks_all:{season}", load_all)
    return ranks_for_team(all_ranks, mlb_team_id)


def _format_team_hitting(s: dict[str, Any]) -> dict[str, Any]:
    return {
        "avg": s.get("avg"),
        "obp": s.get("obp"),
        "ops": s.get("ops"),
        "runs": s.get("runs"),
        "homeRuns": s.get("homeRuns"),
        "baseOnBalls": s.get("baseOnBalls"),
        "strikeOuts": s.get("strikeOuts"),
        "stolenBases": s.get("stolenBases"),
    }


def _format_team_pitching(s: dict[str, Any]) -> dict[str, Any]:
    return {
        "era": s.get("era"),
        "whip": s.get("whip"),
        "saves": s.get("saves"),
        "holds": s.get("holds"),
        "hitsPer9Inn": s.get("hitsPer9Inn"),
        "homeRunsPer9": s.get("homeRunsPer9"),
        "walksPer9Inn": s.get("walksPer9Inn"),
        "strikeoutsPer9Inn": s.get("strikeoutsPer9Inn"),
    }


def _format_team_fielding(s: dict[str, Any]) -> dict[str, Any]:
    return {
        "fielding": s.get("fielding"),
        "errors": s.get("errors"),
        "doublePlays": s.get("doublePlays"),
        "stolenBases": s.get("stolenBases"),
        "caughtStealing": s.get("caughtStealing"),
        # DRS / OAA are not in MLB Stats API team season fielding; Statcast-only.
        "drs": None,
        "oaa": None,
    }


def _team_display_name(db: dict[str, Any], fallback: str | None = None) -> str:
    """Prefer MLB official ``name``; location_name/team_name are OOTP stadium fields."""
    name = (db.get("name") or fallback or "").strip()
    if name:
        return name
    loc = (db.get("location_name") or "").strip()
    nick = (db.get("team_name") or "").strip()
    if loc and nick:
        return f"{loc} {nick}"
    return (db.get("abbreviation") or "").strip()


def fetch_standings(season: int, teams_by_id: dict[int, dict[str, Any]]) -> dict[str, Any]:
    def load() -> dict[str, Any]:
        client = _mlb_client()
        leagues: list[dict[str, Any]] = []
        for league_id, league_name in _LEAGUE_IDS:
            data = client.get_json(
                "/standings", {"leagueId": league_id, "season": season}
            )
            divisions: list[dict[str, Any]] = []
            for record in data.get("records") or []:
                div_id = (record.get("division") or {}).get("id")
                if div_id is None:
                    div_id = record.get("divisionId")
                div_name = division_label(div_id)
                meta = DIVISION_META.get(div_id) if div_id else None
                team_rows: list[dict[str, Any]] = []
                for tr in record.get("teamRecords") or []:
                    tid = (tr.get("team") or {}).get("id")
                    if tid is None:
                        continue
                    db = teams_by_id.get(tid, {})
                    mlb_team = (tr.get("team") or {}).get("name")
                    streak = tr.get("streak") or {}
                    team_rows.append(
                        {
                            "mlb_team_id": tid,
                            "name": db.get("name") or mlb_team,
                            "location_name": db.get("location_name"),
                            "team_name": db.get("team_name"),
                            "display_name": _team_display_name(db, mlb_team),
                            "abbreviation": db.get("abbreviation"),
                            "wins": tr.get("wins"),
                            "losses": tr.get("losses"),
                            "gamesPlayed": tr.get("gamesPlayed"),
                            "winningPercentage": tr.get("winningPercentage"),
                            "gamesBack": tr.get("gamesBack"),
                            "divisionRank": tr.get("divisionRank"),
                            "leagueRank": tr.get("leagueRank"),
                            "streak": streak,
                            "streakCode": streak.get("streakCode"),
                            "runsScored": tr.get("runsScored"),
                            "runsAllowed": tr.get("runsAllowed"),
                        }
                    )
                team_rows.sort(
                    key=lambda r: (
                        int(r["divisionRank"])
                        if str(r.get("divisionRank", "")).isdigit()
                        else 99
                    )
                )
                divisions.append(
                    {
                        "division_id": div_id,
                        "division_name": div_name,
                        "league_short": (
                            "AL"
                            if meta and meta[0].startswith("American")
                            else "NL"
                            if meta
                            else None
                        ),
                        "teams": team_rows,
                    }
                )
            _DIV_ORDER = {"East": 0, "Central": 1, "West": 2}

            def _div_sort_key(d: dict[str, Any]) -> tuple[int, str]:
                name = d.get("division_name") or ""
                for part, idx in _DIV_ORDER.items():
                    if part in name:
                        return (idx, name)
                return (9, name)

            divisions.sort(key=_div_sort_key)
            leagues.append(
                {
                    "league_id": league_id,
                    "league_name": league_name,
                    "divisions": divisions,
                }
            )
        return {"season": season, "leagues": leagues}

    return _cached(f"standings:{season}", load)
