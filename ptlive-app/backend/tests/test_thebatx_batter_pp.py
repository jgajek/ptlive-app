"""THE BAT X → PT Live batter E[PP]."""

from ptlive.thebatx.batter_pp import (
    expected_hits_bonus_pp,
    hit_components_from_projection,
    thebatx_batter_expected_pp,
)


def test_hit_components_from_raw_splits():
    row = {
        "h": 1.17,
        "hr": 0.39,
        "raw": {"1B": "0.52", "2B": "0.24", "3B": "0.02"},
    }
    s, d, t, hr, total = hit_components_from_projection(row)
    assert abs(s - 0.52) < 0.01
    assert abs(d - 0.24) < 0.01
    assert abs(t - 0.02) < 0.01
    assert abs(hr - 0.39) < 0.01
    assert abs(total - 1.17) < 0.05


def test_hits_bonus_zero_when_ab_below_four():
    assert expected_hits_bonus_pp(1.17, ab=3.79) == 0.0


def test_hits_bonus_truncated_below_uncapped():
    truncated = expected_hits_bonus_pp(1.44, ab=4.39)
    assert 0.5 < truncated < 1.5


def test_hits_bonus_small_at_typical_lambda():
    bonus = expected_hits_bonus_pp(1.12, ab=4.13)
    assert 0 <= bonus < 1.5


def test_ohtani_sample_total_in_range():
    row = {
        "h": 1.17,
        "hr": 0.39,
        "ab": 3.79,
        "r": 1.10,
        "rbi": 0.85,
        "sb": 0.13,
        "bb": 0.66,
        "raw": {"1B": "0.52", "2B": "0.24", "3B": "0.02", "HBP": "0.03"},
    }
    ev = thebatx_batter_expected_pp(row)
    assert 20 <= ev["total_pp"] <= 30
    assert ev["hits_bonus_4plus_pp"] == 0.0
    assert ev["hr_bonus_3plus_pp"] == 0.0
