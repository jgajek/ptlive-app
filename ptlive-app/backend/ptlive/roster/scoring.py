"""PT Live PP from MLB boxscore JSON lines (same rules as fantasy_mlb.scoring)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def ip_string_to_outs(ip: str | float | int | None) -> int:
    if ip is None:
        return 0
    s = str(ip).strip()
    if not s:
        return 0
    if "." not in s:
        return int(float(s)) * 3
    whole, frac = s.split(".", 1)
    w = int(whole) if whole else 0
    f = int(frac[0]) if frac else 0
    if f not in (0, 1, 2):
        f = min(max(f, 0), 2)
    return w * 3 + f


def innings_pitch_pp(outs: int) -> int:
    if outs <= 0:
        return 0
    return (outs * 4) // 3


def quality_start(pitching: dict[str, Any]) -> bool:
    if pitching.get("gamesStarted", 0) < 1:
        return False
    er = int(pitching.get("earnedRuns") or 0)
    if er > 3:
        return False
    outs = ip_string_to_outs(pitching.get("inningsPitched"))
    return outs >= 18


def _merge_breakdown(acc: dict[str, float], parts: dict[str, float]) -> None:
    for k, v in parts.items():
        acc[k] = acc.get(k, 0.0) + float(v)


def _pitch_count(pitching: dict[str, Any]) -> int:
    for key in ("pitchesThrown", "numberOfPitches"):
        raw = pitching.get(key)
        if raw is not None and raw != "":
            return int(raw)
    return 0


def outs_to_ip_display(outs: int) -> str:
    if outs <= 0:
        return "0"
    whole = outs // 3
    rem = outs % 3
    if rem == 0:
        return str(whole)
    return f"{whole}.{rem}"


def _merge_stat_counts(acc: dict[str, Any], parts: dict[str, Any]) -> None:
    for k, v in parts.items():
        if k == "ip_outs":
            acc["ip_outs"] = int(acc.get("ip_outs", 0)) + int(v)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            acc[k] = int(acc.get(k, 0)) + int(v)
        else:
            acc[k] = v


def _finalize_stat_counts(acc: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    ip_outs = int(acc.pop("ip_outs", 0))
    if ip_outs > 0:
        out["ip"] = outs_to_ip_display(ip_outs)
    for k, v in acc.items():
        if v is None or v == "" or v == 0:
            continue
        out[k] = v
    return out


def batter_game_stat_counts(batting: dict[str, Any]) -> dict[str, Any]:
    if not batting:
        return {}
    singles = int(batting.get("hits") or 0)
    singles -= int(batting.get("doubles") or 0)
    singles -= int(batting.get("triples") or 0)
    singles -= int(batting.get("homeRuns") or 0)
    singles = max(singles, 0)
    hits = int(batting.get("hits") or 0)
    hr = int(batting.get("homeRuns") or 0)

    parts: dict[str, Any] = {
        "1b": singles,
        "2b": int(batting.get("doubles") or 0),
        "3b": int(batting.get("triples") or 0),
        "hr": hr,
        "bb": int(batting.get("baseOnBalls") or 0),
        "hbp": int(batting.get("hitByPitch") or 0),
        "r": int(batting.get("runs") or 0),
        "rbi": int(batting.get("rbi") or 0),
        "sb": int(batting.get("stolenBases") or 0),
        "cs": int(batting.get("caughtStealing") or 0),
    }
    if hr >= 3:
        parts["hr_bonus_3plus"] = hr
    if hits >= 4:
        parts["hits_bonus_4plus"] = hits - 3
    return {k: v for k, v in parts.items() if v}


def pitcher_game_stat_counts(pitching: dict[str, Any]) -> dict[str, Any] | None:
    scored = score_pitcher_game(pitching)
    if scored is None:
        return None

    so = int(pitching.get("strikeOuts") or 0)
    bb = int(pitching.get("baseOnBalls") or 0)
    hbp = int(pitching.get("hitBatsmen") or 0)
    er = int(pitching.get("earnedRuns") or 0)
    outs = ip_string_to_outs(pitching.get("inningsPitched"))

    parts: dict[str, Any] = {"ip_outs": outs, "k": so, "bb": bb, "hbp": hbp, "er": er}
    if int(pitching.get("wins") or 0):
        parts["w"] = 1
    if int(pitching.get("completeGames") or 0):
        parts["cg"] = 1
    if int(pitching.get("shutouts") or 0):
        parts["sho"] = 1
    if so >= 10:
        parts["k_bonus_10plus"] = 1
    if scored.role == "SP" and quality_start(pitching):
        parts["qs"] = 1
    if scored.role == "RP":
        if int(pitching.get("saves") or 0):
            parts["sv"] = 1
        if int(pitching.get("holds") or 0):
            parts["hld"] = 1
        if int(pitching.get("blownSaves") or 0):
            parts["bs"] = 1

    return {k: v for k, v in parts.items() if v}


def accumulate_daily_stat_counts(
    lines: list[tuple[dict[str, Any] | None, dict[str, Any] | None]],
    *,
    mode: str,
) -> dict[str, Any]:
    """Sum raw stat counts for one player on one day (keys align with PP breakdown)."""
    acc: dict[str, Any] = {}

    for batting, pitching in lines:
        if mode == "batter" and batting:
            _merge_stat_counts(acc, batter_game_stat_counts(batting))
        elif mode in ("sp", "rp_combined") and pitching:
            parts = pitcher_game_stat_counts(pitching)
            if parts is None:
                continue
            if mode == "sp":
                scored = score_pitcher_game(pitching)
                if scored is None or scored.role != "SP":
                    continue
            _merge_stat_counts(acc, parts)

    return _finalize_stat_counts(acc)


def count_daily_pitches_thrown(
    lines: list[tuple[dict[str, Any] | None, dict[str, Any] | None]],
) -> int:
    total = 0
    for _batting, pitching in lines:
        if pitching:
            total += _pitch_count(pitching)
    return total


def merge_overall_stat_counts(
    batting: dict[str, Any],
    pitching: dict[str, Any],
) -> dict[str, Any]:
    """Merge hitter + pitcher daily counts; disambiguate shared ``bb`` key."""
    out = dict(batting)
    for k, v in pitching.items():
        if k not in out:
            out[k] = v
        elif k == "bb":
            out[k] = f"{out[k]}/{v}"
        else:
            out[k] = v
    return out


@dataclass
class BatterPoints:
    points: float
    breakdown: dict[str, float] = field(default_factory=dict)


@dataclass
class PitcherPoints:
    points: float
    role: str
    breakdown: dict[str, float] = field(default_factory=dict)


def score_batter_game(batting: dict[str, Any]) -> BatterPoints:
    if not batting:
        return BatterPoints(0.0, {})

    singles = int(batting.get("hits") or 0)
    singles -= int(batting.get("doubles") or 0)
    singles -= int(batting.get("triples") or 0)
    singles -= int(batting.get("homeRuns") or 0)
    singles = max(singles, 0)

    doubles = int(batting.get("doubles") or 0)
    triples = int(batting.get("triples") or 0)
    hr = int(batting.get("homeRuns") or 0)
    hits = int(batting.get("hits") or 0)
    bb = int(batting.get("baseOnBalls") or 0)
    hbp = int(batting.get("hitByPitch") or 0)

    parts: dict[str, float] = {}
    parts["1b"] = singles * 4
    parts["2b"] = doubles * 6
    parts["3b"] = triples * 10
    parts["hr"] = hr * 15
    if hr >= 3:
        parts["hr_bonus_3plus"] = 100
    if hits >= 4:
        parts["hits_bonus_4plus"] = (hits - 3) * 25
    parts["r"] = int(batting.get("runs") or 0) * 6
    parts["rbi"] = int(batting.get("rbi") or 0) * 6
    parts["bb"] = bb * 3
    parts["hbp"] = hbp * 3
    parts["sb"] = int(batting.get("stolenBases") or 0) * 10
    parts["cs"] = int(batting.get("caughtStealing") or 0) * -2

    return BatterPoints(sum(parts.values()), parts)


def batter_plate_appearances(batting: dict[str, Any] | None) -> int:
    if not batting:
        return 0
    pa = int(batting.get("plateAppearances") or 0)
    if pa > 0:
        return pa
    ab = int(batting.get("atBats") or 0)
    bb = int(batting.get("baseOnBalls") or 0)
    hbp = int(batting.get("hitByPitch") or 0)
    sf = int(batting.get("sacFlies") or 0)
    sh = int(batting.get("sacBunts") or 0)
    ci = int(batting.get("catcherInterference") or 0)
    return ab + bb + hbp + sf + sh + ci


def count_daily_plate_appearances(
    lines: list[tuple[dict[str, Any] | None, dict[str, Any] | None]],
    *,
    mode: str | None,
) -> int:
    """
    Batting plate appearances, or pitcher batters faced for SP/RP scoring modes.
    """
    total = 0
    if mode in ("sp", "rp_combined"):
        for _batting, pitching in lines:
            if not pitching:
                continue
            scored = score_pitcher_game(pitching)
            if scored is None:
                continue
            if mode == "sp" and scored.role != "SP":
                continue
            total += int(pitching.get("battersFaced") or 0)
        return total

    for batting, _pitching in lines:
        if batting:
            total += batter_plate_appearances(batting)
    return total


def count_daily_batters_faced(
    lines: list[tuple[dict[str, Any] | None, dict[str, Any] | None]],
) -> int:
    """Sum batters faced across all pitching lines for the day."""
    total = 0
    for _batting, pitching in lines:
        if pitching:
            total += int(pitching.get("battersFaced") or 0)
    return total


def score_pitcher_game(pitching: dict[str, Any]) -> PitcherPoints | None:
    """
    ``gamesStarted`` >= 1 uses SP rules; otherwise RP (including reliever spot starts).
    """
    if not pitching:
        return None
    outs_recorded = ip_string_to_outs(pitching.get("inningsPitched"))
    if pitching.get("gamesPitched", 0) < 1 and outs_recorded <= 0:
        return None

    is_sp = int(pitching.get("gamesStarted") or 0) >= 1
    role = "SP" if is_sp else "RP"

    bb = int(pitching.get("baseOnBalls") or 0)
    hbp = int(pitching.get("hitBatsmen") or 0)
    so = int(pitching.get("strikeOuts") or 0)
    er = int(pitching.get("earnedRuns") or 0)
    ip_pts = float(innings_pitch_pp(outs_recorded))

    parts: dict[str, float] = {}
    if is_sp:
        parts["w"] = int(pitching.get("wins") or 0) * 20
        parts["cg"] = int(pitching.get("completeGames") or 0) * 50
        parts["sho"] = int(pitching.get("shutouts") or 0) * 100
        parts["ip"] = ip_pts
        parts["k"] = so * 2
        if so >= 10:
            parts["k_bonus_10plus"] = 40
        parts["qs"] = 5 if quality_start(pitching) else 0
        parts["er"] = er * -2
        parts["bb"] = bb * -1
        parts["hbp"] = hbp * -1
    else:
        parts["w"] = int(pitching.get("wins") or 0) * 12
        parts["sv"] = int(pitching.get("saves") or 0) * 35
        parts["hld"] = int(pitching.get("holds") or 0) * 20
        parts["ip"] = ip_pts
        parts["k"] = so * 3
        parts["er"] = er * -2
        parts["bs"] = int(pitching.get("blownSaves") or 0) * -1
        parts["bb"] = bb * -1
        parts["hbp"] = hbp * -1

    return PitcherPoints(sum(parts.values()), role, parts)


def accumulate_daily_lines(
    lines: list[tuple[dict[str, Any] | None, dict[str, Any] | None]],
    *,
    mode: str,
) -> tuple[float, dict[str, float], int, bool]:
    """
    Sum per-game breakdowns for one player on one day.

    ``mode``: ``batter`` | ``sp`` | ``rp_combined``
    """
    total = 0.0
    breakdown: dict[str, float] = {}
    games = 0
    live = False

    for batting, pitching in lines:
        if mode == "batter" and batting:
            scored = score_batter_game(batting)
            games += 1
            total += scored.points
            _merge_breakdown(breakdown, scored.breakdown)
        elif mode in ("sp", "rp_combined") and pitching:
            scored = score_pitcher_game(pitching)
            if scored is None:
                continue
            if mode == "sp" and scored.role != "SP":
                continue
            games += 1
            total += scored.points
            _merge_breakdown(breakdown, scored.breakdown)

    return total, breakdown, games, live
