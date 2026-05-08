from __future__ import annotations

from dataclasses import dataclass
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
    """
    PT Live-style inning PP: 4 PP per inning, with fractional thirds truncated.

    Matches OOTP PT vs MLB boxchecks (e.g. 0.2 IP → 2 outs → ``(2*4)//3 == 2`` PP,
    not ``8/3``). Same as integer ``(outs * 4) // 3``.
    """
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


@dataclass(frozen=True)
class BatterPoints:
    points: float
    breakdown: dict[str, float]


def score_batter_game(batting: dict[str, Any]) -> BatterPoints:
    """Points for one player's batting line in a single game."""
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

    bb_hbp = int(batting.get("baseOnBalls") or 0) + int(batting.get("hitByPitch") or 0)

    parts: dict[str, float] = {}
    parts["singles"] = singles * 4
    parts["doubles"] = doubles * 6
    parts["triples"] = triples * 10
    parts["home_runs"] = hr * 15
    if hr >= 3:
        parts["home_run_bonus_3plus"] = 100
    if hits >= 4:
        parts["hits_bonus_4plus_each"] = (hits - 3) * 25
    parts["runs"] = int(batting.get("runs") or 0) * 6
    parts["rbi"] = int(batting.get("rbi") or 0) * 6
    parts["walk_hbp"] = bb_hbp * 3
    parts["stolen_bases"] = int(batting.get("stolenBases") or 0) * 10
    parts["caught_stealing"] = int(batting.get("caughtStealing") or 0) * -2

    return BatterPoints(sum(parts.values()), parts)


@dataclass(frozen=True)
class PitcherPoints:
    points: float
    role: str
    breakdown: dict[str, float]


def score_pitcher_game(pitching: dict[str, Any]) -> PitcherPoints | None:
    """Points for one pitching line. Returns None if no meaningful pitching stat line."""
    if not pitching:
        return None
    outs_recorded = ip_string_to_outs(pitching.get("inningsPitched"))
    if pitching.get("gamesPitched", 0) < 1 and outs_recorded <= 0:
        return None

    is_sp = int(pitching.get("gamesStarted") or 0) >= 1
    role = "SP" if is_sp else "RP"

    bb_hbp = int(pitching.get("baseOnBalls") or 0) + int(pitching.get("hitBatsmen") or 0)
    so = int(pitching.get("strikeOuts") or 0)
    er = int(pitching.get("earnedRuns") or 0)
    ip_pts = float(innings_pitch_pp(outs_recorded))

    parts: dict[str, float] = {}
    if is_sp:
        parts["win"] = int(pitching.get("wins") or 0) * 20
        parts["complete_game"] = int(pitching.get("completeGames") or 0) * 50
        parts["shutout"] = int(pitching.get("shutouts") or 0) * 100
        parts["innings"] = ip_pts
        parts["strikeouts"] = so * 2
        if so >= 10:
            parts["strikeout_bonus_10plus"] = 40
        parts["quality_start"] = 5 if quality_start(pitching) else 0
        parts["earned_runs"] = er * -2
        parts["walk_hbp"] = bb_hbp * -1
    else:
        parts["win"] = int(pitching.get("wins") or 0) * 12
        parts["save"] = int(pitching.get("saves") or 0) * 35
        parts["hold"] = int(pitching.get("holds") or 0) * 20
        parts["innings"] = ip_pts
        parts["strikeouts"] = so * 3
        parts["earned_runs"] = er * -2
        parts["blown_save"] = int(pitching.get("blownSaves") or 0) * -1
        parts["walk_hbp"] = bb_hbp * -1

    return PitcherPoints(sum(parts.values()), role, parts)
