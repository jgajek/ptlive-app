"""Truncated Poisson helpers for THE BAT X tail bonuses."""

from __future__ import annotations

import math


def poisson_pmf(k: int, lam: float) -> float:
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-lam) * (lam**k) / math.factorial(k)


def truncated_tail_prob(lam: float, k_min: int, k_max: int) -> float:
    """P(X >= k_min) for Poisson(λ) truncated to 0..k_max."""
    if k_min > k_max or lam <= 0:
        return 0.0
    pmf = [poisson_pmf(k, lam) for k in range(k_max + 1)]
    norm = sum(pmf)
    if norm <= 0:
        return 0.0
    return sum(pmf[j] for j in range(k_min, k_max + 1)) / norm


def expected_threshold_bonus_pp(
    lam: float,
    *,
    threshold: int,
    bonus_points: float,
    k_max: int,
) -> float:
    """E[bonus_points × 1_{X≥threshold}] with truncated Poisson on 0..k_max."""
    if k_max < threshold or lam <= 0:
        return 0.0
    p = truncated_tail_prob(lam, threshold, k_max)
    return bonus_points * p


def expected_tail_sum_bonus_pp(
    lam: float,
    *,
    k_min: int,
    k_max: int,
    unit: float,
) -> float:
    """
    Σ_{k≥k_min} unit × P(X ≥ k) on truncated Poisson — used for 4+ hits PP.

    E[(H−3)×25 × 1_{H≥4}] = 25 × Σ_{k≥4} P(H ≥ k).
    """
    if lam <= 0 or k_max < k_min:
        return 0.0
    total = 0.0
    for k in range(k_min, k_max + 1):
        total += unit * truncated_tail_prob(lam, k, k_max)
    return total
