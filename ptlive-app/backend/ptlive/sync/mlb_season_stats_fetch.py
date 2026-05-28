"""Standard season stats via MLB Stats API (Savant player page Standard tab)."""

from __future__ import annotations

from typing import Any

from ptlive.mlb_api import MlbStatsClient


def _parse_rate(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return round(float(value), 3)
    s = str(value).strip()
    if not s or s == "-":
        return None
    try:
        return round(float(s), 3)
    except ValueError:
        return None


def _parse_number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s or s == "-":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def normalize_hitting_stat(stat: dict[str, Any]) -> dict[str, Any]:
    return {
        "g": stat.get("gamesPlayed"),
        "pa": stat.get("plateAppearances"),
        "ab": stat.get("atBats"),
        "r": stat.get("runs"),
        "h": stat.get("hits"),
        "2b": stat.get("doubles"),
        "3b": stat.get("triples"),
        "hr": stat.get("homeRuns"),
        "rbi": stat.get("rbi"),
        "bb": stat.get("baseOnBalls"),
        "so": stat.get("strikeOuts"),
        "sb": stat.get("stolenBases"),
        "cs": stat.get("caughtStealing"),
        "hbp": stat.get("hitByPitch"),
        "avg": _parse_rate(stat.get("avg")),
        "obp": _parse_rate(stat.get("obp")),
        "slg": _parse_rate(stat.get("slg")),
        "ops": _parse_rate(stat.get("ops")),
    }


def normalize_pitching_stat(stat: dict[str, Any]) -> dict[str, Any]:
    era = _parse_number(stat.get("era"))
    whip = _parse_number(stat.get("whip"))
    return {
        "bf": stat.get("battersFaced"),
        "w": stat.get("wins"),
        "l": stat.get("losses"),
        "era": round(era, 2) if era is not None else None,
        "g": stat.get("gamesPlayed"),
        "gs": stat.get("gamesStarted"),
        "sv": stat.get("saves"),
        "ip": stat.get("inningsPitched"),
        "h": stat.get("hits"),
        "r": stat.get("runs"),
        "er": stat.get("earnedRuns"),
        "hr": stat.get("homeRuns"),
        "bb": stat.get("baseOnBalls"),
        "so": stat.get("strikeOuts"),
        "whip": round(whip, 2) if whip is not None else None,
    }


def _season_splits(
    client: MlbStatsClient,
    *,
    season: int,
    group: str,
) -> list[dict[str, Any]]:
    splits: list[dict[str, Any]] = []
    offset = 0
    limit = 1000
    while True:
        payload = client.get_json(
            "/stats",
            {
                "stats": "season",
                "group": group,
                "season": season,
                "gameType": "R",
                "playerPool": "All",
                "limit": limit,
                "offset": offset,
            },
            use_disk_cache=False,
        )
        batch = (payload.get("stats") or [{}])[0].get("splits") or []
        if not batch:
            break
        splits.extend(batch)
        if len(batch) < limit:
            break
        offset += limit
    return splits


def fetch_season_standard_stats(
    season: int,
    *,
    client: MlbStatsClient | None = None,
) -> dict[str, Any]:
    """Bulk regular-season standard lines keyed by MLBAM id."""
    mlb = client or MlbStatsClient(cache_dir=None, delay_s=0.15)
    batters: dict[int, dict[str, Any]] = {}
    pitchers: dict[int, dict[str, Any]] = {}

    for split in _season_splits(mlb, season=season, group="hitting"):
        player = split.get("player") or {}
        pid = player.get("id")
        stat = split.get("stat") or {}
        if pid is None or not stat:
            continue
        batters[int(pid)] = normalize_hitting_stat(stat)

    for split in _season_splits(mlb, season=season, group="pitching"):
        player = split.get("player") or {}
        pid = player.get("id")
        stat = split.get("stat") or {}
        if pid is None or not stat:
            continue
        pitchers[int(pid)] = normalize_pitching_stat(stat)

    return {
        "season": season,
        "batters": batters,
        "pitchers": pitchers,
        "counts": {"batter": len(batters), "pitcher": len(pitchers)},
    }
