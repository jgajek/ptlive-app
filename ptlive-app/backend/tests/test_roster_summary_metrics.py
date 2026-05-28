from ptlive.roster.roster_summary_metrics import compute_roster_summary_metrics


def test_compute_roster_summary_metrics_sums_by_slot() -> None:
    cards = {
        1: {
            "batter_pp_season": {"median_pp": 10.0, "pp_per_game": 11.0},
            "thebatx_pp": 12.0,
            "rotowire_pp_bat": 9.0,
            "odds_pp_bat": 8.0,
        },
        2: {
            "sp_pp_season": {"median_pp": 20.0, "pp_per_game": 21.0},
            "thebatx_sp_pp": 22.0,
            "rotowire_pp_sp": 19.0,
            "odds_pp_sp": 18.0,
        },
    }
    assignments = {"C": 1, "SP1": 2}
    m = compute_roster_summary_metrics(assignments, cards)
    assert m["filled_slots"] == 2
    assert m["med_pp_sum"] == 30.0
    assert m["pp_per_game_sum"] == 32.0
    assert m["batx_pp_total"] == 34.0
    assert m["rotowire_pp_total"] == 28.0
    assert m["odds_pp_total"] == 26.0
