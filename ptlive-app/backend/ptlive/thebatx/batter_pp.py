"""Expected PT Live batter PP from THE BAT X mean counting stats."""

from __future__ import annotations

import json
import math
from typing import Any

from ptlive.thebatx.poisson import expected_tail_sum_bonus_pp

# Single-game plate appearances: 4+ hits needs at least 4 AB; cap at 5 AB max.
MAX_GAME_AB = 5.0


def _as_float(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return 0.0


def _raw_dict(row: dict[str, Any]) -> dict[str, Any]:
    raw = row.get("raw")
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def hit_components_from_projection(row: dict[str, Any]) -> tuple[float, float, float, float, float]:
    """
    Return (singles, doubles, triples, hr, total_hits) from typed columns + raw CSV fields.
    """
    raw = _raw_dict(row)
    hr = _as_float(row.get("hr"))
    h = _as_float(row.get("h"))
    b1 = _as_float(raw.get("1B"))
    b2 = _as_float(raw.get("2B"))
    b3 = _as_float(raw.get("3B"))

    if b1 > 0 or b2 > 0 or b3 > 0:
        singles = max(0.0, b1)
        doubles = max(0.0, b2)
        triples = max(0.0, b3)
        total_h = singles + doubles + triples + hr
        if h > 0 and abs(total_h - h) > 0.05:
            scale = h / total_h if total_h > 0 else 1.0
            singles *= scale
            doubles *= scale
            triples *= scale
            hr *= scale
        return singles, doubles, triples, hr, h if h > 0 else total_h

    if h > 0:
        xbh_est = hr + 0.35 * max(0.0, h - hr)
        doubles = min(max(0.0, h - hr) * 0.35, h - hr)
        triples = 0.0
        singles = max(0.0, h - hr - doubles - triples)
        return singles, doubles, triples, hr, h

    return 0.0, 0.0, 0.0, hr, hr


def max_hits_from_ab(ab: float | None, *, cap: float = MAX_GAME_AB) -> int:
    """Most hits possible in one game: one per AB, capped at ``cap`` (default 5)."""
    if ab is None:
        effective_ab = cap
    else:
        effective_ab = min(cap, max(0.0, _as_float(ab)))
    return int(math.floor(effective_ab))


def expected_hits_bonus_pp(
    mean_hits: float,
    ab: float | None = None,
    *,
    max_ab: float = MAX_GAME_AB,
) -> float:
    """
    E[(H - 3) × 25 × 1_{H≥4}] with Poisson(λ = mean_hits) truncated to 0..floor(min(AB, max_ab)).

    Uncapped Poisson overstates 4+ hit paths when projected AB < 4 (impossible to
    reach the bonus). HR3+ omitted elsewhere.
    """
    max_h = max_hits_from_ab(ab, cap=max_ab)
    return expected_tail_sum_bonus_pp(
        max(0.0, mean_hits),
        k_min=4,
        k_max=max_h,
        unit=25.0,
    )


def thebatx_batter_expected_pp(row: dict[str, Any]) -> dict[str, Any]:
    """
    Map one THE BAT X hitter projection row to PT Live E[PP] components.

    HR3+ bonus omitted (negligible at projected HR rates).
    """
    singles, doubles, triples, hr, mean_h = hit_components_from_projection(row)
    raw = _raw_dict(row)

    r = _as_float(row.get("r"))
    rbi = _as_float(row.get("rbi"))
    sb = _as_float(row.get("sb"))
    bb = _as_float(row.get("bb"))
    hbp = _as_float(raw.get("HBP"))
    cs = _as_float(raw.get("CS"))

    parts: dict[str, float] = {
        "singles_pp": singles * 4.0,
        "doubles_pp": doubles * 6.0,
        "triples_pp": triples * 10.0,
        "home_runs_pp": hr * 15.0,
        "runs_pp": r * 6.0,
        "rbi_pp": rbi * 6.0,
        "bb_hbp_pp": (bb + hbp) * 3.0,
        "sb_pp": sb * 10.0,
        "cs_pp": cs * -2.0,
    }
    ab = _as_float(row.get("ab"))
    hits_bonus = expected_hits_bonus_pp(
        mean_h if mean_h > 0 else singles + doubles + triples + hr,
        ab if ab > 0 else None,
    )
    parts["hits_bonus_4plus_pp"] = hits_bonus
    parts["hr_bonus_3plus_pp"] = 0.0

    total = sum(parts.values())
    return {
        **{k: round(v, 4) for k, v in parts.items()},
        "total_pp": round(total, 2),
        "mean_hits": round(mean_h, 3),
        "max_hits_cap": max_hits_from_ab(ab if ab > 0 else None),
        "projection_basis": "thebatx",
    }
