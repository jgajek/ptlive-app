"""H2H matchup skill: Log5 on hitter-favorable rates.

The matchup model is Bill James Log5 on hitter-favorable rates (not percentiles).
The grid then ranks each pair's expected rate within the hitter rate
distribution to produce a display percentile aligned with Savant's hitter scale.
"""

from __future__ import annotations

from ptlive.h2h.metrics import H2hMetricConfig, Transform

_CLAMP_LO = 0.001
_CLAMP_HI = 0.999


def _clamp_prob(p: float) -> float:
    return max(_CLAMP_LO, min(_CLAMP_HI, p))


def normalize_rate(raw: object, scale: str) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    if not (v == v):  # NaN
        return None
    if scale == "pct":
        if v > 1.0:
            v = v / 100.0
        return _clamp_prob(v)
    if v > 1.0:
        v = v / 100.0
    return _clamp_prob(v)


def apply_transform(value: float, transform: Transform) -> float:
    if transform == "complement":
        return _clamp_prob(1.0 - value)
    return value


def extract_event_rate(stats: dict, metric: H2hMetricConfig) -> float | None:
    """Raw event rate (0–1) without any hitter-favorable transform."""
    return normalize_rate(stats.get(metric.value_key), metric.scale)


def extract_skill_rate(stats: dict, metric: H2hMetricConfig, *, role: str) -> float | None:
    """Hitter-favorable rate: higher = better outcome for the hitter."""
    rate = extract_event_rate(stats, metric)
    if rate is None:
        return None
    transform: Transform = metric.hitter_transform if role == "batter" else metric.pitcher_transform
    return apply_transform(rate, transform)


def log5_matchup(p_hitter: float, p_pitcher: float, p_league: float) -> float:
    """Bill James Log5 expected rate on hitter-favorable scale."""
    h = _clamp_prob(p_hitter)
    p = _clamp_prob(p_pitcher)
    lg = _clamp_prob(p_league)
    num = (h * p) / lg
    den = num + ((1.0 - h) * (1.0 - p)) / (1.0 - lg)
    if den <= 0:
        return lg
    return _clamp_prob(num / den)


def compute_matchup_hf_rate(
    hitter_stats: dict,
    pitcher_stats: dict,
    metric: H2hMetricConfig,
    league_rate_hf: float,
) -> float | None:
    """Expected matchup rate on hitter-favorable scale via Log5."""
    h = extract_skill_rate(hitter_stats, metric, role="batter")
    p = extract_skill_rate(pitcher_stats, metric, role="pitcher")
    if h is None or p is None:
        return None
    return log5_matchup(h, p, league_rate_hf)


def hf_to_event_rate(hf_rate: float | None, metric: H2hMetricConfig) -> float | None:
    """Undo the hitter transform to recover the actual displayed event rate."""
    if hf_rate is None:
        return None
    if metric.hitter_transform == "complement":
        return _clamp_prob(1.0 - hf_rate)
    return hf_rate


def league_skill_mean(rates: list[float]) -> float:
    if not rates:
        return 0.5
    return sum(rates) / len(rates)


def savant_percentile_rank(stats: dict, metric: H2hMetricConfig) -> float | None:
    """Read Savant's published hitter/pitcher percentile (0–100) for the metric."""
    raw = stats.get(metric.percentile_key)
    if raw is None or raw == "":
        return None
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    if not (v == v) or v < 0 or v > 100:
        return None
    return v


def rank_in_distribution(
    rate: float | None,
    sorted_distribution: list[float],
) -> float | None:
    """Percentile rank (1–100) of `rate` in an ascending sorted distribution."""
    if rate is None or not sorted_distribution:
        return None
    import bisect

    lo = bisect.bisect_left(sorted_distribution, rate)
    hi = bisect.bisect_right(sorted_distribution, rate)
    midpoint = (lo + hi) / 2.0
    n = len(sorted_distribution)
    pct = (midpoint + 0.5) / n * 100.0
    return max(1.0, min(100.0, pct))
