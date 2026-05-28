"""Fetch Baseball Savant leaderboards via pybaseball (CSV export endpoints)."""

from __future__ import annotations

import io
import math
import os
from typing import Any

import pandas as pd
import requests

DATASETS = (
    "statcast",
    "expected",
    "percentile",
    "discipline",
    "bat_tracking",
    "sprint_speed",
    "fastball_velo",
)

_SAVANT_TIMEOUT = 60


def enable_pybaseball_cache() -> None:
    cache_dir = os.environ.get("PYBASEBALL_CACHE", "/tmp/pybaseball-cache")
    try:
        from pybaseball.cache.cache_config import CacheConfig

        CacheConfig.cache_directory = cache_dir
        from pybaseball import cache as pb_cache

        pb_cache.enable()
    except Exception:
        pass


def _json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if hasattr(value, "item"):
        try:
            value = value.item()
        except Exception:
            pass
    if isinstance(value, (int, float, str, bool)):
        return value
    return str(value)


def dataframe_to_player_map(df: pd.DataFrame) -> dict[int, dict[str, Any]]:
    """Map MLBAM id → flat stat dict (NaN omitted)."""
    if df is None or df.empty:
        return {}
    out: dict[int, dict[str, Any]] = {}
    for row in df.to_dict("records"):
        raw_id = row.get("player_id")
        if raw_id is None:
            continue
        try:
            pid = int(raw_id)
        except (TypeError, ValueError):
            continue
        stats: dict[str, Any] = {}
        for key, val in row.items():
            if key == "player_id":
                continue
            jv = _json_value(val)
            if jv is not None:
                stats[str(key)] = jv
        out[pid] = stats
    return out


def _player_name(stats: dict[str, Any]) -> str | None:
    combined = stats.get("last_name, first_name") or stats.get("player_name")
    if combined:
        return str(combined)
    first = stats.get("first_name")
    last = stats.get("last_name")
    if first or last:
        return " ".join(p for p in (first, last) if p)
    return None


_PERCENTILE_ID_KEYS = frozenset(
    {
        "player_id",
        "player_name",
        "last_name, first_name",
        "first_name",
        "last_name",
        "year",
    }
)


def namespace_percentile_stats(stats: dict[str, Any]) -> dict[str, Any]:
    """Prefix percentile-rank fields so they cannot clobber Savant rate/count columns."""
    return {
        f"pct_{key}": val
        for key, val in stats.items()
        if key not in _PERCENTILE_ID_KEYS
    }


def merge_player_datasets(*maps: dict[int, dict[str, Any]]) -> dict[int, dict[str, Any]]:
    merged: dict[int, dict[str, Any]] = {}
    for m in maps:
        for pid, stats in m.items():
            merged.setdefault(pid, {}).update(stats)
    return merged


def _fetch_savant_csv(url: str) -> pd.DataFrame:
    resp = requests.get(url, timeout=_SAVANT_TIMEOUT)
    resp.raise_for_status()
    return pd.read_csv(io.StringIO(resp.content.decode("utf-8")))


def fetch_custom_discipline(season: int, role: str) -> dict[int, dict[str, Any]]:
    """Plate-discipline rates from Savant custom leaderboard (raw K/BB/Whiff/Chase %)."""
    selections = "k_percent,bb_percent,whiff_percent,oz_swing_percent"
    url = (
        "https://baseballsavant.mlb.com/leaderboard/custom"
        f"?year={season}&type={role}&filter=&min=0&selections={selections}&csv=true"
    )
    df = _fetch_savant_csv(url)
    out: dict[int, dict[str, Any]] = {}
    for row in df.to_dict("records"):
        raw_id = row.get("player_id")
        if raw_id is None:
            continue
        try:
            pid = int(raw_id)
        except (TypeError, ValueError):
            continue
        stats: dict[str, Any] = {}
        for key in ("k_percent", "bb_percent", "whiff_percent"):
            jv = _json_value(row.get(key))
            if jv is not None:
                stats[key] = jv
        chase = _json_value(row.get("oz_swing_percent"))
        if chase is not None:
            stats["chase_percent"] = chase
        if stats:
            out[pid] = stats
    return out


def fetch_bat_tracking(season: int) -> dict[int, dict[str, Any]]:
    """Bat speed and squared-up rate from Savant bat-tracking leaderboard."""
    url = (
        "https://baseballsavant.mlb.com/leaderboard/bat-tracking"
        f"?type=batter&year={season}&csv=true"
    )
    df = _fetch_savant_csv(url)
    out: dict[int, dict[str, Any]] = {}
    for row in df.to_dict("records"):
        raw_id = row.get("id") or row.get("player_id")
        if raw_id is None:
            continue
        try:
            pid = int(raw_id)
        except (TypeError, ValueError):
            continue
        stats: dict[str, Any] = {}
        bat_speed = _json_value(row.get("avg_bat_speed"))
        if bat_speed is not None:
            stats["bat_speed"] = bat_speed
        squared = _json_value(row.get("squared_up_per_swing"))
        if squared is not None:
            stats["squared_up_rate"] = squared * 100
        if stats:
            out[pid] = stats
    return out


def fetch_sprint_speed(season: int) -> dict[int, dict[str, Any]]:
    from pybaseball import statcast_sprint_speed

    return dataframe_to_player_map(statcast_sprint_speed(season, min_opp=0))


def fetch_pitcher_fastball_velo(season: int) -> dict[int, dict[str, Any]]:
    from pybaseball import statcast_pitcher_pitch_arsenal

    df = statcast_pitcher_pitch_arsenal(season, minP=0)
    out: dict[int, dict[str, Any]] = {}
    for row in df.to_dict("records"):
        raw_id = row.get("pitcher") or row.get("player_id")
        if raw_id is None:
            continue
        try:
            pid = int(raw_id)
        except (TypeError, ValueError):
            continue
        velo = _json_value(row.get("ff_avg_speed"))
        if velo is not None:
            out[pid] = {"fb_velocity": velo}
    return out


def fetch_batter_datasets(season: int) -> dict[str, dict[int, dict[str, Any]]]:
    from pybaseball import (
        statcast_batter_exitvelo_barrels,
        statcast_batter_expected_stats,
        statcast_batter_percentile_ranks,
    )

    return {
        "statcast": dataframe_to_player_map(
            statcast_batter_exitvelo_barrels(season, minBBE=0)
        ),
        "expected": dataframe_to_player_map(
            statcast_batter_expected_stats(season, minPA=0)
        ),
        "percentile": dataframe_to_player_map(statcast_batter_percentile_ranks(season)),
        "discipline": fetch_custom_discipline(season, "batter"),
        "bat_tracking": fetch_bat_tracking(season),
        "sprint_speed": fetch_sprint_speed(season),
    }


def fetch_pitcher_datasets(season: int) -> dict[str, dict[int, dict[str, Any]]]:
    from pybaseball import (
        statcast_pitcher_exitvelo_barrels,
        statcast_pitcher_expected_stats,
        statcast_pitcher_percentile_ranks,
    )

    return {
        "statcast": dataframe_to_player_map(
            statcast_pitcher_exitvelo_barrels(season, minBBE=0)
        ),
        "expected": dataframe_to_player_map(
            statcast_pitcher_expected_stats(season, minPA=0)
        ),
        "percentile": dataframe_to_player_map(statcast_pitcher_percentile_ranks(season)),
        "discipline": fetch_custom_discipline(season, "pitcher"),
        "fastball_velo": fetch_pitcher_fastball_velo(season),
    }


def _merge_role_parts(parts: dict[str, dict[int, dict[str, Any]]]) -> dict[int, dict[str, Any]]:
    maps: list[dict[int, dict[str, Any]]] = []
    for name, data in parts.items():
        if name == "percentile":
            maps.append(
                {pid: namespace_percentile_stats(stats) for pid, stats in data.items()}
            )
        else:
            maps.append(data)
    return merge_player_datasets(*maps)


def fetch_team_expected_stats(
    season: int,
    role: str,
    abbr_to_team_id: dict[str, int],
) -> dict[int, dict[str, Any]]:
    """Team expected stats from Savant (batter-team / pitcher-team leaderboards)."""
    savant_type = "batter-team" if role == "batter" else "pitcher-team"
    url = (
        "https://baseballsavant.mlb.com/leaderboard/expected_statistics"
        f"?type={savant_type}&year={season}&csv=true"
    )
    df = _fetch_savant_csv(url)
    out: dict[int, dict[str, Any]] = {}
    stat_keys = (
        "team",
        "team_id",
        "year",
        "pa",
        "bip",
        "ba",
        "est_ba",
        "est_ba_minus_ba_diff",
        "slg",
        "est_slg",
        "est_slg_minus_slg_diff",
        "woba",
        "est_woba",
        "est_woba_minus_woba_diff",
    )
    for row in df.to_dict("records"):
        abbr = str(row.get("team_id") or "").strip().upper()
        tid = abbr_to_team_id.get(abbr)
        if tid is None:
            continue
        stats: dict[str, Any] = {}
        for key in stat_keys:
            jv = _json_value(row.get(key))
            if jv is not None:
                stats[key] = jv
        if stats:
            out[int(tid)] = stats
    return out


def fetch_season_team_stats(
    season: int,
    abbr_to_team_id: dict[str, int],
) -> dict[str, Any]:
    """Return merged batter/pitcher team maps keyed by ``mlb_team_id``."""
    batters = fetch_team_expected_stats(season, "batter", abbr_to_team_id)
    pitchers = fetch_team_expected_stats(season, "pitcher", abbr_to_team_id)
    return {
        "season": season,
        "batters": batters,
        "pitchers": pitchers,
        "counts": {"batter": len(batters), "pitcher": len(pitchers)},
    }


def fetch_season_player_stats(season: int) -> dict[str, Any]:
    """Return merged batter/pitcher maps plus per-dataset counts."""
    enable_pybaseball_cache()
    batter_parts = fetch_batter_datasets(season)
    pitcher_parts = fetch_pitcher_datasets(season)

    batters = _merge_role_parts(batter_parts)
    pitchers = _merge_role_parts(pitcher_parts)

    return {
        "season": season,
        "batters": batters,
        "pitchers": pitchers,
        "datasets": {
            "batter": {k: len(v) for k, v in batter_parts.items()},
            "pitcher": {k: len(v) for k, v in pitcher_parts.items()},
        },
    }


def display_name(stats: dict[str, Any]) -> str | None:
    return _player_name(stats)
