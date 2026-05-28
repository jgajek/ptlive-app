"""PP period totals for roster builder (matches player card detail game logs)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from ptlive.api.player_pp_history import (
    _batter_had_pa,
    _fetch_team_games,
    _pp_view_to_mode,
    _score_line,
    fetch_player_pp_game_log,
)
from ptlive.roster.rules import ALL_SLOTS
from ptlive.roster.scoring import score_batter_game

_BATTER_SLOTS = frozenset(
    {"C", "1B", "2B", "3B", "SS", "LF", "CF", "RF", "DH", "UTIL1", "UTIL2"}
)
_SP_SLOTS = frozenset({"SP1", "SP2"})
_RP_SLOTS = frozenset({"RP1", "RP2"})


def _team_id_from_card(card: dict[str, Any]) -> int | None:
    tid = card.get("mlb_team_id")
    if tid is None:
        return None
    return int(tid)


def _bulk_pitcher_period_totals(
    conn: Any,
    *,
    season: int,
    mlbam_ids: list[int],
    view: str,
) -> dict[int, float]:
    if not mlbam_ids:
        return {}
    mode, limit = _pp_view_to_mode(view)
    with conn.cursor() as cur:
        cur.execute(
            """
            select
              pgl.mlbam_id,
              pgl.batting,
              pgl.pitching,
              pgl.game_date,
              g.scheduled_instant,
              pgl.game_pk
            from public.player_game_lines pgl
            join public.games g on g.game_pk = pgl.game_pk
            where pgl.season = %s
              and pgl.mlbam_id = any(%s)
            order by
              pgl.mlbam_id,
              pgl.game_date desc,
              g.scheduled_instant desc nulls last,
              pgl.game_pk desc
            """,
            (season, mlbam_ids),
        )
        rows = cur.fetchall()

    by_player: dict[int, list[tuple[Any, ...]]] = defaultdict(list)
    for row in rows:
        by_player[int(row[0])].append(row)

    out: dict[int, float] = {}
    for mid in mlbam_ids:
        total = 0.0
        count = 0
        for _mlbam_id, batting, pitching, *_rest in by_player.get(mid, []):
            scored = _score_line(batting, pitching, mode=mode)
            if scored is None:
                continue
            points, _, _ = scored
            total += float(points)
            count += 1
            if count >= limit:
                break
        out[mid] = round(total, 2)
    return out


def _bulk_hitter_team_period_totals(
    conn: Any,
    *,
    season: int,
    player_teams: dict[int, int],
    limit: int = 7,
) -> dict[int, float]:
    if not player_teams:
        return {}

    team_games: dict[int, list[tuple[Any, ...]]] = {}
    all_game_pks: set[int] = set()
    for tid in set(player_teams.values()):
        rows = _fetch_team_games(
            conn, season=season, mlb_team_id=tid, limit=limit
        )
        team_games[tid] = rows
        for row in rows:
            all_game_pks.add(int(row[0]))

    lines_by_player_game: dict[tuple[int, int], Any] = {}
    if all_game_pks:
        with conn.cursor() as cur:
            cur.execute(
                """
                select mlbam_id, game_pk, batting
                from public.player_game_lines
                where season = %s
                  and mlbam_id = any(%s)
                  and game_pk = any(%s)
                """,
                (season, list(player_teams.keys()), list(all_game_pks)),
            )
            for mlbam_id, game_pk, batting in cur.fetchall():
                lines_by_player_game[(int(mlbam_id), int(game_pk))] = batting

    out: dict[int, float] = {}
    for mid, tid in player_teams.items():
        total = 0.0
        for row in team_games.get(tid, []):
            gpk = int(row[0])
            batting = lines_by_player_game.get((mid, gpk))
            if batting and _batter_had_pa(batting):
                total += float(score_batter_game(batting).points)
        out[mid] = round(total, 2)
    return out


def attach_pp_period_for_slot(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
    slot: str,
) -> None:
    """
    Set pp_bat_period / pp_sp_period / pp_rp_period using the same game-log windows
    as the player card detail panel (7 hitter games, 5 SP starts, 5 RP apps).
    """
    slot = slot.strip().upper()
    if slot not in ALL_SLOTS:
        return

    need_hitter = slot in _BATTER_SLOTS
    need_sp = slot in _SP_SLOTS or slot in _RP_SLOTS
    need_rp = slot in _RP_SLOTS

    mlbam_ids: list[int] = []
    for card in cards:
        card["pp_bat_period"] = 0.0
        card["pp_sp_period"] = 0.0
        card["pp_rp_period"] = 0.0
        mlbam = card.get("mlbam_id")
        if mlbam is not None:
            mlbam_ids.append(int(mlbam))

    unique_ids = sorted(set(mlbam_ids))

    hitter_with_team: dict[int, int] = {}
    hitter_no_team: list[int] = []
    if need_hitter:
        for card in cards:
            mlbam = card.get("mlbam_id")
            if mlbam is None:
                continue
            mid = int(mlbam)
            tid = _team_id_from_card(card)
            if tid is not None:
                hitter_with_team[mid] = tid
            elif mid not in hitter_no_team:
                hitter_no_team.append(mid)

    hitter_cache: dict[int, float] = {}
    if need_hitter:
        hitter_cache.update(
            _bulk_hitter_team_period_totals(
                conn, season=season, player_teams=hitter_with_team
            )
        )
        for mid in hitter_no_team:
            log = fetch_player_pp_game_log(
                conn, season=season, mlbam_id=mid, view="hitter"
            )
            hitter_cache[mid] = float(log.get("period_total") or 0)

    sp_cache = (
        _bulk_pitcher_period_totals(conn, season=season, mlbam_ids=unique_ids, view="sp")
        if need_sp
        else {}
    )
    rp_cache = (
        _bulk_pitcher_period_totals(conn, season=season, mlbam_ids=unique_ids, view="rp")
        if need_rp
        else {}
    )

    for card in cards:
        mlbam = card.get("mlbam_id")
        if mlbam is None:
            continue
        mid = int(mlbam)
        if need_hitter:
            card["pp_bat_period"] = hitter_cache.get(mid, 0.0)
        if need_sp:
            card["pp_sp_period"] = sp_cache.get(mid, 0.0)
        if need_rp:
            card["pp_rp_period"] = rp_cache.get(mid, 0.0)


def attach_team_roster_pp_totals(
    conn: Any,
    roster: list[dict[str, Any]],
    *,
    season: int,
    mlb_team_id: int,
) -> None:
    """PP period totals for team roster rows (same windows as player card detail)."""
    if not roster:
        return
    mlbam_ids = sorted({int(r["mlbam_id"]) for r in roster})
    player_teams = {mid: int(mlb_team_id) for mid in mlbam_ids}
    hitter_cache = _bulk_hitter_team_period_totals(
        conn, season=season, player_teams=player_teams
    )
    sp_cache = _bulk_pitcher_period_totals(
        conn, season=season, mlbam_ids=mlbam_ids, view="sp"
    )
    rp_cache = _bulk_pitcher_period_totals(
        conn, season=season, mlbam_ids=mlbam_ids, view="rp"
    )
    for row in roster:
        mid = int(row["mlbam_id"])
        row["pp_bat_period"] = hitter_cache.get(mid, 0.0)
        row["pp_sp_period"] = sp_cache.get(mid, 0.0)
        row["pp_rp_period"] = rp_cache.get(mid, 0.0)
