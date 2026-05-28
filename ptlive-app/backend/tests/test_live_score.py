from ptlive.roster.live_score import (
    format_live_score_line,
    linescore_from_api,
    linescore_from_boxscore,
)


def test_format_home_favorite_live_line():
    assert (
        format_live_score_line(
            team_side="home",
            away_abbr="TOR",
            home_abbr="LAD",
            away_runs=2,
            home_runs=3,
            inning=7,
            inning_half="Bottom",
        )
        == "vs TOR, 3-2 Bot 7"
    )


def test_format_away_live_line():
    assert (
        format_live_score_line(
            team_side="away",
            away_abbr="NYY",
            home_abbr="ATH",
            away_runs=0,
            home_runs=3,
            inning=2,
            inning_half="Middle",
        )
        == "@ATH, 0-3 Mid 2"
    )


def test_linescore_from_api_parses_feed_and_nested_boxscore():
    feed = {
        "currentInning": 7,
        "inningState": "Bottom",
        "teams": {"away": {"runs": 2}, "home": {"runs": 3}},
    }
    assert linescore_from_api(feed) == {
        "linescore_away_runs": 2,
        "linescore_home_runs": 3,
        "linescore_inning": 7,
        "linescore_inning_half": "Bottom",
    }
    assert linescore_from_boxscore({"linescore": feed}) == linescore_from_api(feed)


def test_format_live_score_line_none_without_runs():
    assert (
        format_live_score_line(
            team_side="home",
            away_abbr="TOR",
            home_abbr="LAD",
            away_runs=None,
            home_runs=None,
            inning=3,
            inning_half="Top",
        )
        is None
    )
