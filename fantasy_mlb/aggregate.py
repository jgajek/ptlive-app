from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from fantasy_mlb.mlb_api import MlbStatsClient
from fantasy_mlb.scoring import score_batter_game, score_pitcher_game


def _final_game(game: dict[str, Any]) -> bool:
    st = game.get("status") or {}
    return st.get("abstractGameState") == "Final"


def _player_label(side_players: dict[str, Any], player_id: int) -> str:
    key = f"ID{player_id}"
    block = side_players.get(key) or {}
    person = block.get("person") or {}
    return str(person.get("fullName") or key)


def _team_abbr_from_side(side_block: dict[str, Any]) -> str:
    team = side_block.get("team") or {}
    return str(team.get("abbreviation") or "").strip()


def _bump_team_count(row: PlayerSeasonTotal, side_block: dict[str, Any]) -> None:
    abbr = _team_abbr_from_side(side_block)
    if not abbr:
        return
    row.team_counts[abbr] = row.team_counts.get(abbr, 0) + 1


def majority_team_abbr(player: PlayerSeasonTotal) -> str:
    if not player.team_counts:
        return ""
    return max(player.team_counts.items(), key=lambda kv: kv[1])[0]


def attach_team_and_primary_position(
    rows: list[dict[str, Any]],
    result: AggregationResult,
    meta_by_id: dict[int, dict[str, str | None]],
) -> None:
    """Fill team (3-letter) and position abbreviation (e.g. SS, CF) on ranking rows."""
    for row in rows:
        pid = int(row["player_id"])
        pl = result.players.get(pid)
        meta = meta_by_id.get(pid) or {}
        api_team = (meta.get("team") or "").strip()
        api_pos = (meta.get("position") or "").strip()
        fallback_team = majority_team_abbr(pl) if pl else ""
        row["team"] = api_team or fallback_team
        row["position"] = api_pos


@dataclass
class PlayerSeasonTotal:
    player_id: int
    name: str
    batting_points: float = 0.0
    pitching_points: float = 0.0
    sp_points: float = 0.0
    rp_points: float = 0.0
    games_batting: int = 0
    games_pitching: int = 0
    games_sp: int = 0
    games_rp: int = 0
    team_counts: dict[str, int] = field(default_factory=dict)

    @property
    def total_points(self) -> float:
        return self.batting_points + self.pitching_points


@dataclass
class AggregationResult:
    players: dict[int, PlayerSeasonTotal] = field(default_factory=dict)
    games_scored: int = 0
    games_skipped: int = 0


def accumulate_boxscore_into(
    totals: dict[int, PlayerSeasonTotal],
    box: dict[str, Any],
) -> None:
    """Add PP from one MLB Stats API boxscore dict into ``totals`` (mutates in place)."""
    teams = box.get("teams") or {}
    for side in ("away", "home"):
        side_block = teams.get(side) or {}
        players_map = side_block.get("players") or {}

        for pid in side_block.get("batters") or []:
            pid = int(pid)
            key = f"ID{pid}"
            block = players_map.get(key) or {}
            batting = (block.get("stats") or {}).get("batting") or {}
            if not batting:
                continue
            bp = score_batter_game(batting)
            if bp.points == 0 and not _has_plate_appearance(batting):
                continue
            label = _player_label(players_map, pid)
            row = totals.setdefault(pid, PlayerSeasonTotal(player_id=pid, name=label))
            row.name = label
            _bump_team_count(row, side_block)
            row.batting_points += bp.points
            row.games_batting += 1

        for pid in side_block.get("pitchers") or []:
            pid = int(pid)
            key = f"ID{pid}"
            block = players_map.get(key) or {}
            pitching = (block.get("stats") or {}).get("pitching") or {}
            pp = score_pitcher_game(pitching)
            if pp is None:
                continue
            label = _player_label(players_map, pid)
            row = totals.setdefault(pid, PlayerSeasonTotal(player_id=pid, name=label))
            row.name = label
            _bump_team_count(row, side_block)
            row.pitching_points += pp.points
            if pp.role == "SP":
                row.sp_points += pp.points
                row.games_sp += 1
            else:
                row.rp_points += pp.points
                row.games_rp += 1
            row.games_pitching += 1


def aggregate_boxscore_dicts(boxes: list[dict[str, Any]]) -> AggregationResult:
    """Sum PP across saved or in-memory boxscore JSON dicts (same rules as season aggregation)."""
    totals: dict[int, PlayerSeasonTotal] = {}
    for box in boxes:
        accumulate_boxscore_into(totals, box)
    return AggregationResult(players=totals, games_scored=len(boxes), games_skipped=0)


def aggregate_season(
    client: MlbStatsClient,
    *,
    season: int,
    limit_games: int | None = None,
) -> AggregationResult:
    schedule = client.schedule_regular_season(season)
    totals: dict[int, PlayerSeasonTotal] = {}
    scored = 0
    skipped = 0

    for game in schedule:
        if not _final_game(game):
            skipped += 1
            continue
        game_pk = int(game["gamePk"])
        box = client.boxscore(game_pk)
        accumulate_boxscore_into(totals, box)

        scored += 1
        if limit_games is not None and scored >= limit_games:
            break

    return AggregationResult(players=totals, games_scored=scored, games_skipped=skipped)


def _has_plate_appearance(batting: dict[str, Any]) -> bool:
    return int(batting.get("plateAppearances") or 0) > 0


def totals_as_rows(result: AggregationResult) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in sorted(result.players.values(), key=lambda x: x.total_points, reverse=True):
        rows.append(
            {
                "player_id": p.player_id,
                "name": p.name,
                "batting_pp": round(p.batting_points, 2),
                "pitching_pp": round(p.pitching_points, 2),
                "sp_pp": round(p.sp_points, 2),
                "rp_pp": round(p.rp_points, 2),
                "total_pp": round(p.total_points, 2),
                "games_batting": p.games_batting,
                "games_pitching": p.games_pitching,
                "games_sp": p.games_sp,
                "games_rp": p.games_rp,
            }
        )
    return rows


def rank_batters_pp_per_game(
    result: AggregationResult,
    *,
    min_games: int = 1,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in result.players.values():
        if p.games_batting < min_games:
            continue
        gpg = p.batting_points / p.games_batting
        rows.append(
            {
                "player_id": p.player_id,
                "name": p.name,
                "games": p.games_batting,
                "batting_pp": round(p.batting_points, 2),
                "pp_per_game": round(gpg, 3),
            }
        )
    rows.sort(key=lambda r: r["pp_per_game"], reverse=True)
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
    return rows


def rank_sp_pp_per_game(
    result: AggregationResult,
    *,
    min_games: int = 1,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in result.players.values():
        if p.games_sp < min_games:
            continue
        gpg = p.sp_points / p.games_sp
        rows.append(
            {
                "player_id": p.player_id,
                "name": p.name,
                "games": p.games_sp,
                "sp_pp": round(p.sp_points, 2),
                "pp_per_game": round(gpg, 3),
            }
        )
    rows.sort(key=lambda r: r["pp_per_game"], reverse=True)
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
    return rows


def rank_rp_pp_per_game(
    result: AggregationResult,
    *,
    min_games: int = 1,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p in result.players.values():
        if p.games_rp < min_games:
            continue
        gpg = p.rp_points / p.games_rp
        rows.append(
            {
                "player_id": p.player_id,
                "name": p.name,
                "games": p.games_rp,
                "rp_pp": round(p.rp_points, 2),
                "pp_per_game": round(gpg, 3),
            }
        )
    rows.sort(key=lambda r: r["pp_per_game"], reverse=True)
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
    return rows
