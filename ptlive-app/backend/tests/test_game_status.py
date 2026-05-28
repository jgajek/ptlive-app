"""Tests for MLB game in-progress detection (PP LIVE badge)."""

from ptlive.roster.game_status import is_game_in_progress


def test_preview_scheduled_not_live() -> None:
    assert not is_game_in_progress("Preview", "Scheduled")
    assert not is_game_in_progress("Preview", "Pre-Game")
    assert not is_game_in_progress("Preview", "Warmup")


def test_live_abstract_and_detailed() -> None:
    assert is_game_in_progress("Live", "In Progress")
    assert is_game_in_progress("Preview", "In Progress")


def test_final_and_game_over_not_live() -> None:
    assert not is_game_in_progress("Final", "Final")
    assert not is_game_in_progress("Game Over", "Game Over")
