"""MLB-wide team stat rankings (1–30) from /teams/stats."""

from __future__ import annotations

from typing import Any

from ptlive.mlb_api import MlbStatsClient

# (MLB stat JSON key, higher_is_better for rank 1 = best)
_HITTING: list[tuple[str, bool]] = [
    ("avg", True),
    ("obp", True),
    ("ops", True),
    ("runs", True),
    ("homeRuns", True),
    ("baseOnBalls", True),
    ("strikeOuts", False),
    ("stolenBases", True),
]

_PITCHING: list[tuple[str, bool]] = [
    ("era", False),
    ("whip", False),
    ("saves", True),
    ("holds", True),
    ("hitsPer9Inn", False),
    ("homeRunsPer9", False),
    ("walksPer9Inn", False),
    ("strikeoutsPer9Inn", True),
]

_FIELDING: list[tuple[str, bool]] = [
    ("fielding", True),
    ("errors", False),
    ("doublePlays", True),
    ("stolenBases", False),
    ("caughtStealing", True),
]

_GROUP_SPECS: dict[str, list[tuple[str, bool]]] = {
    "hitting": _HITTING,
    "pitching": _PITCHING,
    "fielding": _FIELDING,
}


def _parse_value(raw: Any) -> float | None:
    if raw is None or raw == "" or raw == "-.--":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _rank_values(
    team_values: dict[int, float | None], *, higher_is_better: bool
) -> dict[int, int]:
    pairs = [(tid, v) for tid, v in team_values.items() if v is not None]
    if not pairs:
        return {}
    pairs.sort(key=lambda x: x[1], reverse=higher_is_better)
    ranks: dict[int, int] = {}
    rank = 0
    last_val: float | None = None
    for i, (tid, val) in enumerate(pairs):
        if last_val is None or val != last_val:
            rank = i + 1
            last_val = val
        ranks[tid] = rank
    return ranks


def _splits_by_group(raw: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for g in raw.get("stats") or []:
        name = (g.get("group") or {}).get("displayName", "").lower()
        if name in _GROUP_SPECS:
            out[name] = g.get("splits") or []
    return out


def fetch_team_hitting_values_by_id(
    client: MlbStatsClient, season: int
) -> dict[int, dict[str, float | None]]:
    """Team id -> season hitting stat values (ops, homeRuns, …)."""
    raw = client.get_json(
        "/teams/stats",
        {
            "season": season,
            "group": "hitting",
            "stats": "season",
            "sportId": 1,
        },
    )
    groups = _splits_by_group(raw)
    splits = groups.get("hitting") or []
    per_stat: dict[str, dict[int, float | None]] = {
        key: {} for key, _ in _HITTING
    }
    for sp in splits:
        team = sp.get("team") or {}
        tid = team.get("id")
        if tid is None:
            continue
        tid = int(tid)
        stat = sp.get("stat") or {}
        for key, _hb in _HITTING:
            per_stat[key][tid] = _parse_value(stat.get(key))

    gp_by_tid: dict[int, float | None] = {}
    for sp in splits:
        team = sp.get("team") or {}
        tid = team.get("id")
        if tid is None:
            continue
        stat = sp.get("stat") or {}
        gp_by_tid[int(tid)] = _parse_value(stat.get("gamesPlayed"))

    out: dict[int, dict[str, float | None]] = {}
    for tid in per_stat["ops"]:
        out[tid] = {
            "ops": per_stat["ops"].get(tid),
            "homeRuns": per_stat["homeRuns"].get(tid),
            "strikeOuts": per_stat["strikeOuts"].get(tid),
            "gamesPlayed": gp_by_tid.get(tid),
        }
    return out


def rank_team_stat_per_game(
    values_by_id: dict[int, dict[str, float | None]],
    *,
    stat_key: str,
    higher_is_better: bool,
) -> dict[int, int]:
    """League ranks (1–30) for a counting stat divided by team games played."""
    rates: dict[int, float | None] = {}
    for tid, vals in values_by_id.items():
        gp = vals.get("gamesPlayed")
        total = vals.get(stat_key)
        if gp is not None and gp > 0 and total is not None:
            rates[tid] = float(total) / float(gp)
        else:
            rates[tid] = None
    return _rank_values(rates, higher_is_better=higher_is_better)


def build_mlb_team_stat_ranks(
    client: MlbStatsClient, season: int
) -> dict[str, dict[int, dict[str, int]]]:
    """
    Returns {group: {team_id: {stat_key: rank_1_to_30}}}.
    """
    raw = client.get_json(
        "/teams/stats",
        {
            "season": season,
            "group": "hitting,pitching,fielding",
            "stats": "season",
            "sportId": 1,
        },
    )
    groups = _splits_by_group(raw)
    result: dict[str, dict[int, dict[str, int]]] = {}

    for group_name, specs in _GROUP_SPECS.items():
        splits = groups.get(group_name) or []
        per_stat: dict[str, dict[int, float | None]] = {key: {} for key, _ in specs}
        for sp in splits:
            team = sp.get("team") or {}
            tid = team.get("id")
            if tid is None:
                continue
            tid = int(tid)
            stat = sp.get("stat") or {}
            for key, _hb in specs:
                per_stat[key][tid] = _parse_value(stat.get(key))

        team_ranks: dict[int, dict[str, int]] = {}
        for key, higher in specs:
            ranks = _rank_values(per_stat[key], higher_is_better=higher)
            for tid, r in ranks.items():
                team_ranks.setdefault(tid, {})[key] = r
        result[group_name] = team_ranks

    return result


def ranks_for_team(
    all_ranks: dict[str, dict[int, dict[str, int]]],
    mlb_team_id: int,
) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for group_name, by_team in all_ranks.items():
        team = by_team.get(mlb_team_id, {})
        if team:
            out[group_name] = team
    return out
