"""Format live game score lines for PP tooltips."""

from __future__ import annotations

from typing import Any


def linescore_from_api(payload: dict[str, Any] | None) -> dict[str, Any] | None:
    """
    Parse MLB linescore JSON into stored game columns.

    Runs live on ``GET /game/{pk}/linescore`` (not embedded in boxscore).
    Also accepts a boxscore dict that nests ``linescore`` for compatibility.
    """
    if not payload or not isinstance(payload, dict):
        return None
    if "currentInning" in payload or (
        isinstance(payload.get("teams"), dict)
        and ("away" in payload["teams"] or "home" in payload["teams"])
    ):
        ls = payload
    else:
        nested = payload.get("linescore")
        if not isinstance(nested, dict):
            return None
        ls = nested
    return _parse_linescore_block(ls)


def linescore_from_boxscore(box: dict[str, Any]) -> dict[str, Any] | None:
    """Backward-compatible alias (boxscore rarely includes linescore)."""
    return linescore_from_api(box)


def _parse_linescore_block(ls: dict[str, Any]) -> dict[str, Any] | None:
    teams = ls.get("teams") or {}
    away = teams.get("away") if isinstance(teams.get("away"), dict) else {}
    home = teams.get("home") if isinstance(teams.get("home"), dict) else {}
    inning = ls.get("currentInning")
    half = ls.get("inningState") or ls.get("inningHalf")
    away_runs = _int_or_none(away.get("runs"))
    home_runs = _int_or_none(home.get("runs"))
    if inning is None and half is None and away_runs is None and home_runs is None:
        return None
    try:
        inn = int(inning) if inning is not None else None
    except (TypeError, ValueError):
        inn = None
    return {
        "linescore_away_runs": away_runs,
        "linescore_home_runs": home_runs,
        "linescore_inning": inn,
        "linescore_inning_half": str(half).strip() if half else None,
    }


def _int_or_none(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _short_inning_half(half: str | None) -> str:
    key = (half or "").strip().lower()
    if key == "bottom":
        return "Bot"
    if key == "top":
        return "Top"
    if key == "middle":
        return "Mid"
    if key == "end":
        return "End"
    if not half:
        return ""
    return half.strip()[:3].title()


def format_live_score_line(
    *,
    team_side: str | None,
    away_abbr: str | None,
    home_abbr: str | None,
    away_runs: int | None,
    home_runs: int | None,
    inning: int | None,
    inning_half: str | None,
) -> str | None:
    """
    Player-perspective line, e.g. ``vs TOR, 3-2 Bot 7`` or ``@ATH, 0-3 Mid 2``.
    """
    side = str(team_side or "").lower()
    away = str(away_abbr or "").strip().upper()
    home = str(home_abbr or "").strip().upper()
    if side not in ("home", "away") or not away or not home:
        return None
    if away_runs is None and home_runs is None:
        return None

    if side == "home":
        prefix = f"vs {away}"
        my_runs = home_runs if home_runs is not None else 0
        opp_runs = away_runs if away_runs is not None else 0
    else:
        prefix = f"@{home}"
        my_runs = away_runs if away_runs is not None else 0
        opp_runs = home_runs if home_runs is not None else 0

    half = _short_inning_half(inning_half)
    if inning and half:
        inning_part = f"{half} {inning}"
    elif inning:
        inning_part = str(inning)
    elif half:
        inning_part = half
    else:
        inning_part = ""

    score = f"{my_runs}-{opp_runs}"
    if inning_part:
        return f"{prefix}, {score} {inning_part}"
    return f"{prefix}, {score}"
