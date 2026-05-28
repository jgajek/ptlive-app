"""Tests for SP pool schedule matchup labels."""

from ptlive.api.team_ranks import rank_team_stat_per_game
from ptlive.roster.probable_matchups import (
    opponent_probables_by_team,
    team_probable_starters_by_team,
)
from ptlive.roster.sp_pool_enrich import _hitting_rate_per_game, _is_sp_card, team_matchups_from_schedule


def test_is_sp_card_two_way_non_pitcher_position() -> None:
    """Two-way players (e.g. Ohtani) may be carded as DH/UTIL, not position_code pitcher."""
    ohtani = {
        "position_code": "10",
        "pitcher_subtype": None,
        "is_two_way": True,
        "brefid": "ohtansh01",
    }
    assert _is_sp_card(ohtani) is True
    pure_sp = {"position_code": "1", "pitcher_subtype": "SP", "is_two_way": False}
    assert _is_sp_card(pure_sp) is True
    pure_rp = {"position_code": "1", "pitcher_subtype": "RP", "is_two_way": False}
    assert _is_sp_card(pure_rp) is False


def test_team_matchups_home_and_away() -> None:
    games = [
        {
            "teams": {
                "away": {"team": {"abbreviation": "NYY"}},
                "home": {"team": {"abbreviation": "BOS"}},
            }
        }
    ]
    m = team_matchups_from_schedule(games)
    assert m["NYY"]["matchup_label"] == "@ BOS"
    assert m["BOS"]["matchup_label"] == "vs NYY"
    assert m["NYY"]["opp_abbr"] == "BOS"


def test_team_probable_starters_own_pitcher() -> None:
    games = [
        {
            "gamePk": 1,
            "teams": {
                "away": {
                    "team": {"abbreviation": "CLE"},
                    "probablePitcher": {"id": 2039964, "fullName": "Joseph Cantillo"},
                },
                "home": {
                    "team": {"abbreviation": "WAS"},
                    "probablePitcher": {"id": 999, "fullName": "Other"},
                },
            },
        }
    ]
    own = team_probable_starters_by_team(games)
    assert own["CLE"]["probable_mlbam_id"] == 2039964
    assert own["WAS"]["probable_mlbam_id"] == 999

    opp = opponent_probables_by_team(games)
    assert opp["CLE"]["probable_mlbam_id"] == 999
    assert opp["WAS"]["probable_mlbam_id"] == 2039964


def test_hr_and_so_per_game_ranks() -> None:
    values = {
        1: {"homeRuns": 100.0, "strikeOuts": 800.0, "gamesPlayed": 50.0},
        2: {"homeRuns": 50.0, "strikeOuts": 1200.0, "gamesPlayed": 50.0},
    }
    hr_ranks = rank_team_stat_per_game(values, stat_key="homeRuns", higher_is_better=True)
    so_ranks = rank_team_stat_per_game(values, stat_key="strikeOuts", higher_is_better=False)
    assert hr_ranks[1] == 1
    assert hr_ranks[2] == 2
    assert so_ranks[1] == 2
    assert so_ranks[2] == 1
    assert _hitting_rate_per_game(values[1], "homeRuns") == 2.0
    assert _hitting_rate_per_game(values[2], "strikeOuts") == 24.0
