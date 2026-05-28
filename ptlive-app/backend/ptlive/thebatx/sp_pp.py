"""Expected PT Live SP PP from THE BAT X starter projections."""

from __future__ import annotations

import math
from typing import Any

from ptlive.thebatx.batter_pp import _as_float, _raw_dict
from ptlive.thebatx.poisson import expected_threshold_bonus_pp

# Max outs in a start (9 IP); caps K10+ tail mass.
MAX_STARTER_OUTS = 27
K10_BONUS_PP = 40.0


def max_strikeouts_from_outs(
    outs: float | None,
    ip: float | None = None,
    *,
    cap: int = MAX_STARTER_OUTS,
) -> int:
    """Upper bound on strikeouts given projected outs (≤ one K per out)."""
    o = _as_float(outs) if outs is not None else 0.0
    if o > 0:
        return min(cap, int(math.floor(o)))
    innings = _as_float(ip) if ip is not None else 0.0
    if innings > 0:
        return min(cap, int(math.floor(innings * 3)))
    return cap


def expected_k10_bonus_pp(
    mean_k: float,
    *,
    outs: float | None = None,
    ip: float | None = None,
) -> float:
    """
    P(K ≥ 10) × 40 under Poisson(λ = mean_k) truncated to 0..floor(outs).

    THE BAT does not ship K alt lines; Poisson on projected K is the practical
    model (same family as single-line prop fallback in Odds API).
    """
    max_k = max_strikeouts_from_outs(outs, ip)
    return expected_threshold_bonus_pp(
        max(0.0, mean_k),
        threshold=10,
        bonus_points=K10_BONUS_PP,
        k_max=max_k,
    )


def thebatx_sp_expected_pp(row: dict[str, Any]) -> dict[str, Any]:
    """
    Map one THE BAT X SP row to PT Live E[PP] (starter scoring only).

    Uses projected ``w`` and ``qs`` as P(win) and P(quality start); CG/SHO from
    ``cg`` / raw when present.
    """
    raw = _raw_dict(row)
    outs = _as_float(row.get("outs"))
    ip = _as_float(row.get("ip"))
    k = _as_float(row.get("k"))
    er = _as_float(row.get("er"))
    bb = _as_float(row.get("bb"))
    hbp = _as_float(raw.get("HBP") or raw.get("HB"))
    w = min(1.0, max(0.0, _as_float(row.get("w"))))
    qs = min(1.0, max(0.0, _as_float(row.get("qs"))))
    cg = min(1.0, max(0.0, _as_float(row.get("cg"))))
    cgsh = min(1.0, max(0.0, _as_float(raw.get("CGSH") or raw.get("SHO"))))

    if outs <= 0 and ip > 0:
        outs = ip * 3.0

    parts: dict[str, float] = {
        "innings_pp": (outs * 4.0) / 3.0 if outs > 0 else 0.0,
        "win_pp": w * 20.0,
        "strikeouts_pp": k * 2.0,
        "earned_runs_pp": er * -2.0,
        "bb_hbp_pp": (bb + hbp) * -1.0,
        "qs_pp": qs * 5.0,
        "cg_pp": cg * 50.0,
        "shutout_pp": cgsh * 100.0,
    }
    parts["k_bonus_10plus_pp"] = expected_k10_bonus_pp(k, outs=outs, ip=ip)

    total = sum(parts.values())
    return {
        **{key: round(val, 4) for key, val in parts.items()},
        "total_pp": round(total, 2),
        "mean_k": round(k, 3),
        "mean_outs": round(outs, 2),
        "max_k_cap": max_strikeouts_from_outs(outs, ip),
        "projection_basis": "thebatx",
    }
