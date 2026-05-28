"""Load Savant player pools for H2H precompute."""

from __future__ import annotations

from typing import Any

from ptlive.h2h.matchup_model import (
    extract_skill_rate,
    league_skill_mean,
    savant_percentile_rank,
)
from ptlive.h2h.metrics import H2H_METRICS, H2hMetricConfig


def load_savant_role_pool(conn: Any, *, season: int, role: str) -> dict[int, dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select mlbam_id, stats
            from savant_player_stats
            where season = %s and role = %s
            """,
            (season, role),
        )
        rows = cur.fetchall()
    out: dict[int, dict] = {}
    for mlbam_id, stats in rows:
        if stats is None:
            continue
        payload = dict(stats) if isinstance(stats, dict) else stats
        out[int(mlbam_id)] = payload
    return out


def build_league_means(
    batters: dict[int, dict],
    pitchers: dict[int, dict],
) -> dict[str, float]:
    """Per-metric Log5 anchor from mean hitter-favorable skill rates."""
    means: dict[str, float] = {}
    for metric in H2H_METRICS:
        h_rates: list[float] = []
        for stats in batters.values():
            r = extract_skill_rate(stats, metric, role="batter")
            if r is not None:
                h_rates.append(r)
        p_rates: list[float] = []
        for stats in pitchers.values():
            r = extract_skill_rate(stats, metric, role="pitcher")
            if r is not None:
                p_rates.append(r)
        if not h_rates or not p_rates:
            means[metric.key] = 0.5
            continue
        means[metric.key] = league_skill_mean(
            [league_skill_mean(h_rates), league_skill_mean(p_rates)]
        )
    return means


def skill_rates_for_pool(
    pool: dict[int, dict],
    metric: H2hMetricConfig,
    *,
    role: str,
) -> dict[int, float]:
    out: dict[int, float] = {}
    for mlbam_id, stats in pool.items():
        r = extract_skill_rate(stats, metric, role=role)
        if r is not None:
            out[mlbam_id] = r
    return out


def hitter_hf_distributions(
    batters: dict[int, dict],
) -> dict[str, list[float]]:
    """
    Per-metric ascending list of hitter-favorable rates, restricted to the
    **Savant-qualified hitter pool** (hitters that have a published Savant
    percentile for that metric). Ranking a matchup's expected rate in this pool
    yields a percentile aligned with the left-panel Savant scale.
    """
    dists: dict[str, list[float]] = {}
    for metric in H2H_METRICS:
        rates: list[float] = []
        for stats in batters.values():
            if savant_percentile_rank(stats, metric) is None:
                continue
            r = extract_skill_rate(stats, metric, role="batter")
            if r is not None:
                rates.append(r)
        rates.sort()
        dists[metric.key] = rates
    return dists
