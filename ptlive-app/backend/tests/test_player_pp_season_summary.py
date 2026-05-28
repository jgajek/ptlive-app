from ptlive.api.player_pp_history import compute_season_summary


def test_compute_season_summary_empty():
    assert compute_season_summary([]) == {
        "mean_pp": None,
        "median_pp": None,
        "max_pp": None,
        "total_pp": None,
        "pp_per_game": None,
        "qualified_games": 0,
    }


def test_compute_season_summary_single_game():
    s = compute_season_summary([12.0])
    assert s["mean_pp"] == 12.0
    assert s["median_pp"] == 12.0
    assert s["max_pp"] == 12.0
    assert s["total_pp"] == 12.0
    assert s["pp_per_game"] == 12.0
    assert s["qualified_games"] == 1


def test_compute_season_summary_even_count_median():
    s = compute_season_summary([10.0, 20.0, 30.0, 40.0])
    assert s["median_pp"] == 25.0
    assert s["mean_pp"] == 25.0
    assert s["max_pp"] == 40.0
    assert s["qualified_games"] == 4
