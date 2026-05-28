"""Fetch schedule games and parse MLB Stats API boxscores for hub storage."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from ptlive.mlb_api import MlbStatsClient


@dataclass(frozen=True)
class GameRow:
    game_pk: int
    season: int
    game_date: str
    game_type: str
    away_team_id: int
    home_team_id: int
    abstract_game_state: str | None
    detailed_state: str | None
    scheduled_instant: str | None


@dataclass(frozen=True)
class PlayerGameLineRow:
    game_pk: int
    mlbam_id: int
    season: int
    game_date: str
    team_side: str
    mlb_team_id: int
    batting: dict[str, Any] | None
    pitching: dict[str, Any] | None
    boxscore_name: str | None
    full_name: str | None


def schedule_games_for_date(
    client: MlbStatsClient,
    *,
    date_iso: str,
    game_type: str = "R",
) -> list[dict[str, Any]]:
    data = client.get_json(
        "/schedule",
        {"sportId": 1, "date": date_iso, "gameType": game_type},
        use_disk_cache=False,
    )
    games: list[dict[str, Any]] = []
    for day in data.get("dates") or []:
        games.extend(day.get("games") or [])
    return games


def game_row_from_schedule(game: dict[str, Any], *, season: int) -> GameRow:
    teams = game.get("teams") or {}
    away_team = (teams.get("away") or {}).get("team") or {}
    home_team = (teams.get("home") or {}).get("team") or {}
    status = game.get("status") or {}
    game_date = str(game.get("officialDate") or (game.get("gameDate") or "")[:10])
    scheduled = game.get("gameDate")
    return GameRow(
        game_pk=int(game["gamePk"]),
        season=season,
        game_date=game_date,
        game_type=str(game.get("gameType") or "R"),
        away_team_id=int(away_team["id"]),
        home_team_id=int(home_team["id"]),
        abstract_game_state=status.get("abstractGameState"),
        detailed_state=status.get("detailedState"),
        scheduled_instant=str(scheduled) if scheduled else None,
    )


def parse_player_lines_from_boxscore(
    box: dict[str, Any],
    *,
    game_pk: int,
    season: int,
    game_date: str,
) -> list[PlayerGameLineRow]:
    """Extract per-player batting/pitching dicts from a boxscore payload."""
    teams = box.get("teams") or {}
    lines: list[PlayerGameLineRow] = []
    seen: set[tuple[int, str]] = set()

    for side in ("away", "home"):
        side_block = teams.get(side) or {}
        team = side_block.get("team") or {}
        mlb_team_id = int(team["id"])
        players_map = side_block.get("players") or {}
        participant_ids: set[int] = set()
        for pid in side_block.get("batters") or []:
            participant_ids.add(int(pid))
        for pid in side_block.get("pitchers") or []:
            participant_ids.add(int(pid))

        for key, block in players_map.items():
            if not key.startswith("ID"):
                continue
            try:
                pid = int(key[2:])
            except ValueError:
                continue
            stats = block.get("stats") or {}
            batting = stats.get("batting") or None
            pitching = stats.get("pitching") or None
            if batting or pitching:
                participant_ids.add(pid)

        for pid in sorted(participant_ids):
            key = f"ID{pid}"
            block = players_map.get(key) or {}
            stats = block.get("stats") or {}
            batting = stats.get("batting") or None
            pitching = stats.get("pitching") or None
            if not batting and not pitching:
                continue
            dedupe = (pid, side)
            if dedupe in seen:
                continue
            seen.add(dedupe)
            person = block.get("person") or {}
            lines.append(
                PlayerGameLineRow(
                    game_pk=game_pk,
                    mlbam_id=pid,
                    season=season,
                    game_date=game_date,
                    team_side=side,
                    mlb_team_id=mlb_team_id,
                    batting=batting,
                    pitching=pitching,
                    boxscore_name=person.get("boxscoreName"),
                    full_name=person.get("fullName"),
                )
            )
    return lines


def game_status_from_boxscore(
    box: dict[str, Any], *, game: GameRow
) -> tuple[str | None, str | None]:
    """Prefer boxscore status over schedule when both exist."""
    status = box.get("status") if isinstance(box.get("status"), dict) else {}
    abstract = status.get("abstractGameState") or game.abstract_game_state
    detailed = status.get("detailedState") or game.detailed_state
    return (
        str(abstract) if abstract is not None else None,
        str(detailed) if detailed is not None else None,
    )


def iter_dates_inclusive(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)
