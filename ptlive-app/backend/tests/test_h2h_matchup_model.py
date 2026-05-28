from ptlive.h2h.matchup_model import (
    compute_matchup_hf_rate,
    hf_to_event_rate,
    log5_matchup,
    rank_in_distribution,
    savant_percentile_rank,
)
from ptlive.h2h.metrics import H2H_METRICS
from ptlive.h2h.pools import hitter_hf_distributions


def _metric(key: str):
    return next(m for m in H2H_METRICS if m.key == key)


def test_log5_league_average_near_anchor() -> None:
    lg = 0.25
    mid = log5_matchup(lg, lg, lg)
    assert 0.24 < mid < 0.26


def test_log5_elite_hitter_vs_weak_contact_pitcher() -> None:
    lg = 0.25
    good = log5_matchup(0.32, 0.30, lg)
    avg = log5_matchup(lg, lg, lg)
    assert good > avg


def test_barrel_matchup_below_hitter_when_pitcher_suppresses() -> None:
    """Sánchez-style 7.2% barrel hitter vs 7.1%-allowed suppressor: matchup rate < hitter rate."""
    metric = _metric("pct_brl_percent")
    league_hf = 0.080
    hf = compute_matchup_hf_rate(
        {"brl_percent": 7.2},
        {"brl_percent": 7.1},
        metric,
        league_hf,
    )
    assert hf is not None
    event_rate = hf_to_event_rate(hf, metric)
    assert event_rate is not None
    assert event_rate < 0.072, f"expected matchup barrel rate below hitter's 7.2%, got {event_rate}"
    assert 0.05 < event_rate < 0.072


def test_chase_matchup_above_hitter_when_pitcher_induces_chase() -> None:
    """A 22% chase hitter vs a 35% chase-induced pitcher should chase MORE than their baseline.

    In hitter-favorable terms: discipline drops. Log5 hf < hitter hf.
    """
    metric = _metric("pct_chase_percent")
    league_chase = 0.28
    league_hf = 1.0 - league_chase
    hf = compute_matchup_hf_rate(
        {"chase_percent": 22.0},
        {"chase_percent": 35.0},
        metric,
        league_hf,
    )
    assert hf is not None
    event_rate = hf_to_event_rate(hf, metric)
    assert event_rate is not None
    assert event_rate > 0.22, f"matchup chase rate should exceed hitter's 22%, got {event_rate}"


def test_bb_matchup_below_hitter_vs_elite_control() -> None:
    metric = _metric("pct_bb_percent")
    league_hf = 0.085
    hf = compute_matchup_hf_rate(
        {"bb_percent": 4.2},
        {"bb_percent": 5.8},
        metric,
        league_hf,
    )
    assert hf is not None
    event_rate = hf_to_event_rate(hf, metric)
    assert event_rate is not None
    assert event_rate < 0.042


def test_rank_in_distribution_basic() -> None:
    dist = sorted([0.05, 0.06, 0.07, 0.08, 0.09, 0.10])
    assert rank_in_distribution(0.04, dist) is not None
    low = rank_in_distribution(0.04, dist)
    mid = rank_in_distribution(0.075, dist)
    high = rank_in_distribution(0.12, dist)
    assert low is not None and mid is not None and high is not None
    assert low < mid < high
    assert 0 < low < 20
    assert 80 < high <= 100


def test_rank_in_distribution_none() -> None:
    assert rank_in_distribution(None, [0.1, 0.2]) is None
    assert rank_in_distribution(0.1, []) is None


def test_savant_percentile_rank_reads_pct_field() -> None:
    metric = _metric("pct_brl_percent")
    assert savant_percentile_rank({"pct_brl_percent": 40.0}, metric) == 40.0
    assert savant_percentile_rank({"pct_brl_percent": None}, metric) is None
    assert savant_percentile_rank({"pct_brl_percent": ""}, metric) is None
    assert savant_percentile_rank({"pct_brl_percent": 105.0}, metric) is None


def test_qualified_pool_excludes_non_savant_hitters() -> None:
    """Hitters without a Savant percentile are excluded from the ranking pool."""
    batters = {
        1: {"brl_percent": 5.0, "pct_brl_percent": 30.0},
        2: {"brl_percent": 8.0, "pct_brl_percent": 60.0},
        3: {"brl_percent": 11.0, "pct_brl_percent": 90.0},
        4: {"brl_percent": 50.0},
    }
    dists = hitter_hf_distributions(batters)
    barrel = dists["pct_brl_percent"]
    assert len(barrel) == 3
    assert max(barrel) < 0.50


def test_lower_matchup_rate_yields_lower_pct_than_hitter() -> None:
    """If the matchup pushes the hitter's rate down, his rank should go down too."""
    metric = _metric("pct_brl_percent")
    qualified = sorted([0.03, 0.05, 0.063, 0.072, 0.085, 0.10, 0.12, 0.14, 0.18])
    hitter_rate = 0.072
    matchup_rate = 0.063
    h_pct = rank_in_distribution(hitter_rate, qualified)
    m_pct = rank_in_distribution(matchup_rate, qualified)
    assert h_pct is not None and m_pct is not None
    assert m_pct < h_pct
