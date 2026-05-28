from ptlive.api.player_pp_history import (
    _score_season_lines_to_pp_totals,
    collect_season_pp_totals_bulk,
    compute_season_summary,
    season_pp_summaries_bulk,
)


def test_score_season_lines_hitter_and_sp_modes() -> None:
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
    rows = [(batting, sp_pitching)]

    hitter_pp = _score_season_lines_to_pp_totals(rows, mode="batter")
    sp_pp = _score_season_lines_to_pp_totals(rows, mode="sp")
    assert len(hitter_pp) == 1
    assert len(sp_pp) == 1
    assert hitter_pp[0] > 0
    assert sp_pp[0] > 0


def test_season_pp_summaries_bulk_uses_shared_lines() -> None:
    batting = {
        "plateAppearances": 3,
        "atBats": 3,
        "hits": 1,
        "doubles": 0,
        "triples": 0,
        "homeRuns": 0,
        "runs": 0,
        "rbi": 0,
        "baseOnBalls": 0,
        "strikeOuts": 1,
    }
    lines = {99: [(batting, None)]}
    totals = collect_season_pp_totals_bulk(
        None,
        season=2026,
        mlbam_ids=[99],
        view="hitter",
        lines_by_mlbam=lines,
    )
    summary = season_pp_summaries_bulk(
        None,
        season=2026,
        mlbam_ids=[99],
        view="hitter",
        lines_by_mlbam=lines,
    )
    assert totals[99]
    assert summary[99]["qualified_games"] == 1
    assert summary[99]["median_pp"] == compute_season_summary(totals[99])["median_pp"]
