"""Tests for season PP precompute helpers."""

from __future__ import annotations

from ptlive.season_pp.precompute import compute_summary_rows


def test_compute_summary_rows_hitter_and_sp() -> None:
    batting = {
        "plateAppearances": 4,
        "atBats": 4,
        "hits": 2,
        "doubles": 0,
        "triples": 0,
        "homeRuns": 0,
        "runs": 1,
        "rbi": 1,
        "baseOnBalls": 0,
        "strikeOuts": 0,
    }
    sp_pitching = {
        "gamesStarted": 1,
        "battersFaced": 20,
        "inningsPitched": "6.0",
        "hits": 4,
        "runs": 2,
        "earnedRuns": 2,
        "baseOnBalls": 1,
        "strikeOuts": 6,
        "homeRuns": 1,
    }
    lines = {545361: [(batting, sp_pitching)]}
    rows = compute_summary_rows(lines)
    views = {view for _mid, view, _summary in rows}
    assert views == {"hitter", "sp"}
    by_view = {view: summary for _mid, view, summary in rows}
    assert by_view["hitter"]["qualified_games"] == 1
    assert by_view["sp"]["qualified_games"] == 1
    assert by_view["hitter"]["median_pp"] is not None
    assert by_view["sp"]["median_pp"] is not None
