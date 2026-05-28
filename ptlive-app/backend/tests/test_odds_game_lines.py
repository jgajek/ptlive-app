"""Tests for Vegas game line parsing."""

from ptlive.odds_api.game_lines import parse_event_game_lines


def test_parse_event_totals_and_h2h():
    event = {
        "id": "evt1",
        "home_team": "Baltimore Orioles",
        "away_team": "Tampa Bay Rays",
        "commence_time": "2026-05-25T23:05:00Z",
        "bookmakers": [
            {
                "key": "fanduel",
                "title": "FanDuel",
                "markets": [
                    {
                        "key": "totals",
                        "outcomes": [
                            {"name": "Over", "price": -122, "point": 7.5},
                            {"name": "Under", "price": 100, "point": 7.5},
                        ],
                    },
                    {
                        "key": "h2h",
                        "outcomes": [
                            {"name": "Baltimore Orioles", "price": -104},
                            {"name": "Tampa Bay Rays", "price": -112},
                        ],
                    },
                ],
            },
            {
                "key": "draftkings",
                "title": "DraftKings",
                "markets": [
                    {
                        "key": "totals",
                        "outcomes": [
                            {"name": "Over", "price": -115, "point": 8.0},
                            {"name": "Under", "price": -105, "point": 8.0},
                        ],
                    },
                ],
            },
        ],
    }
    row = parse_event_game_lines(event)
    assert row is not None
    assert row["event_id"] == "evt1"
    assert row["total_line"] == 7.75  # median of 7.5 and 8.0
    assert len(row["books"]) == 2
    assert row["books"][0]["h2h_home_price"] == -104
    assert 0 < row["p_over"] < 1


def test_skips_event_without_totals():
    assert parse_event_game_lines({"id": "x", "home_team": "A", "away_team": "B"}) is None
