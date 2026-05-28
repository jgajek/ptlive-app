"""Tests for roster builder and leaderboard slate cutoff."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from ptlive.roster.builder_slate import (
    BUILDER_CUTOFF_MINUTES,
    parse_game_start_et,
    resolve_builder_slate,
    resolve_leaderboard_slate,
)

TZ = ZoneInfo("America/New_York")


def _game(
    *,
    game_pk: int,
    start_iso: str,
    abstract: str = "Preview",
    away: str = "PHI",
    home: str = "NYM",
) -> dict:
    return {
        "gamePk": game_pk,
        "gameDate": start_iso,
        "status": {"abstractGameState": abstract, "detailedState": "Scheduled"},
        "teams": {
            "away": {"team": {"abbreviation": away}},
            "home": {"team": {"abbreviation": home}},
        },
    }


class _FakeMlb:
    def __init__(self, by_date: dict[str, list[dict]]) -> None:
        self.by_date = by_date

    def get_json(self, path: str, params: dict, **kwargs: object) -> dict:
        assert path == "/schedule"
        day = params["date"]
        return {"dates": [{"date": day, "games": self.by_date.get(day, [])}]}


def test_parse_game_start_et_z_suffix() -> None:
    game = _game(game_pk=1, start_iso="2025-06-01T17:05:00Z")
    start = parse_game_start_et(game)
    assert start is not None
    assert start.tzinfo is not None
    assert start.hour == 13
    assert start.minute == 5


def test_builder_before_anchor_cutoff_uses_scoring_day() -> None:
    slate_day = date(2025, 6, 1)
    first = datetime(2025, 6, 1, 19, 5, tzinfo=TZ)
    now = first - timedelta(minutes=BUILDER_CUTOFF_MINUTES + 10)
    client = _FakeMlb(
        {
            slate_day.isoformat(): [
                _game(game_pk=1, start_iso=first.astimezone(ZoneInfo("UTC")).isoformat())
            ]
        }
    )
    cfg = SimpleNamespace(mlb_cache_dir="/tmp", mlb_season=2025)
    with patch_scoring_day(slate_day):
        info = resolve_builder_slate(
            cfg,  # type: ignore[arg-type]
            now=now,
            client=client,  # type: ignore[arg-type]
        )
    assert info["slate_date"] == slate_day.isoformat()
    assert info["is_next_slate"] is False
    assert info["before_anchor_cutoff"] is True
    assert info["seconds_until_cutoff"] > 0


def test_builder_after_anchor_cutoff_uses_next_day() -> None:
    day1 = date(2025, 6, 1)
    day2 = date(2025, 6, 2)
    first = datetime(2025, 6, 1, 13, 5, tzinfo=TZ)
    now = first - timedelta(minutes=5)
    client = _FakeMlb(
        {
            day1.isoformat(): [
                _game(
                    game_pk=1,
                    start_iso=first.astimezone(ZoneInfo("UTC"))
                    .isoformat()
                    .replace("+00:00", "Z"),
                )
            ],
            day2.isoformat(): [
                _game(
                    game_pk=2,
                    start_iso="2025-06-02T23:10:00Z",
                    away="LAD",
                    home="SFG",
                )
            ],
        }
    )
    cfg = SimpleNamespace(mlb_cache_dir="/tmp", mlb_season=2025)
    with patch_scoring_day(day1):
        info = resolve_builder_slate(
            cfg,  # type: ignore[arg-type]
            now=now,
            client=client,  # type: ignore[arg-type]
        )
    assert info["slate_date"] == day2.isoformat()
    assert info["is_next_slate"] is True
    assert info["advance_reason"] == "past_anchor_cutoff"
    assert info["before_anchor_cutoff"] is False


def test_leaderboard_before_anchor_cutoff_uses_previous_day() -> None:
    day0 = date(2025, 5, 31)
    day1 = date(2025, 6, 1)
    first = datetime(2025, 6, 1, 13, 5, tzinfo=TZ)
    now = first - timedelta(minutes=BUILDER_CUTOFF_MINUTES + 10)
    client = _FakeMlb(
        {
            day0.isoformat(): [_game(game_pk=10, start_iso="2025-05-31T23:10:00Z")],
            day1.isoformat(): [
                _game(
                    game_pk=1,
                    start_iso=first.astimezone(ZoneInfo("UTC"))
                    .isoformat()
                    .replace("+00:00", "Z"),
                )
            ],
        }
    )
    cfg = SimpleNamespace(mlb_cache_dir="/tmp", mlb_season=2025)
    with patch_scoring_day(day1):
        info = resolve_leaderboard_slate(
            cfg,  # type: ignore[arg-type]
            now=now,
            client=client,  # type: ignore[arg-type]
        )
    assert info["slate_date"] == day0.isoformat()
    assert info["before_anchor_cutoff"] is True


def test_leaderboard_after_anchor_cutoff_uses_scoring_day_even_if_final() -> None:
    day1 = date(2025, 6, 1)
    day2 = date(2025, 6, 2)
    first = datetime(2025, 6, 1, 13, 5, tzinfo=TZ)
    now = first - timedelta(minutes=5)
    client = _FakeMlb(
        {
            day1.isoformat(): [
                _game(game_pk=1, start_iso="2025-06-01T17:00:00Z", abstract="Final")
            ],
            day2.isoformat(): [_game(game_pk=2, start_iso="2025-06-02T23:10:00Z")],
        }
    )
    cfg = SimpleNamespace(mlb_cache_dir="/tmp", mlb_season=2025)
    with patch_scoring_day(day1):
        info = resolve_leaderboard_slate(
            cfg,  # type: ignore[arg-type]
            now=now,
            client=client,  # type: ignore[arg-type]
        )
    assert info["slate_date"] == day1.isoformat()
    assert info["before_anchor_cutoff"] is False


class patch_scoring_day:
    def __init__(self, day: date) -> None:
        self.day = day
        self._patch = patch(
            "ptlive.roster.builder_slate.scoring_day_et",
            return_value=self.day,
        )

    def __enter__(self) -> None:
        self._patch.start()
        return self

    def __exit__(self, *args: object) -> None:
        self._patch.stop()
