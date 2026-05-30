"""Tests for client cache version tokens."""

from __future__ import annotations

from ptlive.api import cache_version


def test_build_cache_versions_shape() -> None:
    from ptlive.config import AppConfig

    cfg = AppConfig.from_env()
    payload = cache_version.build_cache_versions(cfg)
    assert payload["season"] == cfg.mlb_season
    assert isinstance(payload["calendar_day"], str)
    assert len(payload["player_cards"]) == 16
    assert len(payload["roster_builder"]) == 16
