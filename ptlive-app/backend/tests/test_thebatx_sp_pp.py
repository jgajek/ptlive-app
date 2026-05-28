"""THE BAT X → PT Live SP E[PP]."""

from ptlive.thebatx.sp_pp import expected_k10_bonus_pp, thebatx_sp_expected_pp


def test_k10_bonus_zero_when_outs_below_ten():
    assert expected_k10_bonus_pp(8.0, outs=9.0) == 0.0


def test_k10_bonus_positive_for_high_k_and_depth():
    bonus = expected_k10_bonus_pp(7.75, outs=16.1)
    assert 3.0 < bonus < 20.0


def test_misiorowski_sample_total_in_range():
    row = {
        "outs": 16.1,
        "ip": 5.37,
        "k": 7.75,
        "bb": 2.17,
        "er": 1.94,
        "w": 0.4,
        "qs": 0.35,
        "cg": 0.0,
        "raw": {},
    }
    ev = thebatx_sp_expected_pp(row)
    assert 35 <= ev["total_pp"] <= 55
    assert ev["k_bonus_10plus_pp"] > 0
