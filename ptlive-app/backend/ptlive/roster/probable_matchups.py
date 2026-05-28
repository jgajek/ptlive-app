"""Today's probable SP matchups for roster builder (MLB schedule + light DB lookups)."""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from typing import Any

from ptlive.api.stats_agg import finalize_pitching, merge_pitching
from ptlive.config import AppConfig
from ptlive.mlb_api import MlbStatsClient
from ptlive.roster.daily_pp import scoring_day_et

# abstractGameState values where the game has begun (first pitch thrown or complete).
_STARTED_ABSTRACT = frozenset({"Live", "Final", "Game Over"})
_FINISHED_ABSTRACT = frozenset({"Final", "Game Over"})

_SCHEDULE_MEM_TTL_S = 90.0
_schedule_mem_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}

def schedule_games_with_probables(
    client: MlbStatsClient,
    *,
    date_iso: str,
    use_disk_cache: bool = True,
    mem_cache_ttl_s: float = _SCHEDULE_MEM_TTL_S,
) -> list[dict[str, Any]]:
    now = time.time()
    if mem_cache_ttl_s > 0:
        hit = _schedule_mem_cache.get(date_iso)
        if hit is not None and hit[0] > now:
            return hit[1]

    data = client.get_json(
        "/schedule",
        {
            "sportId": 1,
            "date": date_iso,
            "gameType": "R",
            "hydrate": "probablePitcher,team",
        },
        use_disk_cache=use_disk_cache,
    )
    games: list[dict[str, Any]] = []
    for day in data.get("dates") or []:
        games.extend(day.get("games") or [])
    if mem_cache_ttl_s > 0:
        _schedule_mem_cache[date_iso] = (now + mem_cache_ttl_s, games)
    return games


def game_has_not_started(game: dict[str, Any]) -> bool:
    """True when the game is still scheduled / pre-game (no first pitch yet)."""
    status = game.get("status") or {}
    abstract = str(status.get("abstractGameState") or "").strip()
    if abstract in _STARTED_ABSTRACT:
        return False
    if abstract == "Preview":
        return True
    detailed = str(status.get("detailedState") or "").strip().lower()
    if detailed in ("in progress", "final", "game over"):
        return False
    if detailed in ("scheduled", "pre-game", "warmup", "delayed start", "delayed"):
        return True
    return abstract not in _STARTED_ABSTRACT


def game_is_finished(game: dict[str, Any]) -> bool:
    """True when the game is complete (not live or scheduled)."""
    status = game.get("status") or {}
    abstract = str(status.get("abstractGameState") or "").strip()
    if abstract in _FINISHED_ABSTRACT:
        return True
    detailed = str(status.get("detailedState") or "").strip().lower()
    return detailed in ("final", "game over", "completed")


def probable_slate_day_et(
    cfg: AppConfig,
    *,
    now: datetime | None = None,
    client: MlbStatsClient | None = None,
) -> date:
    """
    Slate date for probables and matchup context.

    Uses the active scoring day (8 AM ET rollover). When every game that day is
    finished, advances to the next calendar day so users see upcoming probables.
    """
    return resolve_probable_slate(cfg, now=now, client=client)[0]


def resolve_probable_slate(
    cfg: AppConfig,
    *,
    now: datetime | None = None,
    client: MlbStatsClient | None = None,
) -> tuple[date, list[dict[str, Any]]]:
    """Return (slate_date, schedule games) for the probable-SP view."""
    candidate = scoring_day_et(now=now)
    mlb = client or MlbStatsClient(cache_dir=cfg.mlb_cache_dir, delay_s=0.2)
    games = schedule_games_with_probables(mlb, date_iso=candidate.isoformat())
    if games and not all(game_is_finished(g) for g in games):
        return candidate, games
    next_day = candidate + timedelta(days=1)
    games_next = schedule_games_with_probables(mlb, date_iso=next_day.isoformat())
    return next_day, games_next


def _team_abbr_from_game_slot(slot: dict[str, Any]) -> str:
    team = slot.get("team") or {}
    return str(team.get("abbreviation") or team.get("teamName") or "").strip()


def _pitch_hand_code(probable: dict[str, Any]) -> str | None:
    code = (probable.get("pitchHand") or {}).get("code")
    if not code:
        return None
    c = str(code).strip().upper()
    return c if c in ("R", "L") else None


def pitch_hand_by_mlbam(conn: Any, mlbam_ids: list[int]) -> dict[int, str | None]:
    if not mlbam_ids:
        return {}
    with conn.cursor() as cur:
        cur.execute(
            """
            select mlbam_id, pitch_hand
            from public.players
            where mlbam_id = any(%s)
            """,
            (mlbam_ids,),
        )
        out: dict[int, str | None] = {}
        for mlbam_id, hand in cur.fetchall():
            c = str(hand or "").strip().upper()
            out[int(mlbam_id)] = c if c in ("R", "L") else None
        return out


def team_probable_starters_by_team(
    games: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """
    Team abbreviation -> that team's own probable starter for the slate.

    Values: probable_mlbam_id, probable_name, game_pk, game_status.
    """
    out: dict[str, dict[str, Any]] = {}
    for game in games:
        teams = game.get("teams") or {}
        away = teams.get("away") or {}
        home = teams.get("home") or {}
        status = (game.get("status") or {}).get("detailedState") or ""
        game_pk = int(game["gamePk"])
        game_time = game.get("gameDate") or ""

        for side, slot in (("away", away), ("home", home)):
            abbr = _team_abbr_from_game_slot(slot)
            if not abbr:
                continue
            prob = slot.get("probablePitcher") or {}
            pid = prob.get("id")
            out[abbr] = {
                "probable_mlbam_id": int(pid) if pid is not None else None,
                "probable_name": str(prob.get("fullName") or "").strip() or None,
                "probable_pitch_hand": _pitch_hand_code(prob),
                "game_pk": game_pk,
                "game_time_utc": game_time,
                "game_status": status,
                "side": side,
            }
    return out


def opponent_probables_by_team(
    games: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """
    Team abbreviation -> opposing probable starter for ``date_iso`` games.

    Values: probable_mlbam_id, probable_name, game_pk, game_status.
    """
    out: dict[str, dict[str, Any]] = {}
    for game in games:
        teams = game.get("teams") or {}
        away = teams.get("away") or {}
        home = teams.get("home") or {}
        away_abbr = _team_abbr_from_game_slot(away)
        home_abbr = _team_abbr_from_game_slot(home)
        status = (game.get("status") or {}).get("detailedState") or ""
        game_pk = int(game["gamePk"])
        game_time = game.get("gameDate") or ""

        for side, abbr, opp_slot in (
            ("away", away_abbr, home),
            ("home", home_abbr, away),
        ):
            if not abbr:
                continue
            prob = opp_slot.get("probablePitcher") or {}
            pid = prob.get("id")
            out[abbr] = {
                "probable_mlbam_id": int(pid) if pid is not None else None,
                "probable_name": str(prob.get("fullName") or "").strip() or None,
                "probable_pitch_hand": _pitch_hand_code(prob),
                "game_pk": game_pk,
                "game_time_utc": game_time,
                "game_status": status,
                "side": side,
            }
    return out


def season_pitching_by_mlbam(conn: Any, *, season: int) -> dict[int, dict[str, Any]]:
    """Season pitching totals and rates from synced boxscores."""
    with conn.cursor() as cur:
        cur.execute(
            """
            select mlbam_id, pitching
            from public.player_game_lines
            where season = %s
              and pitching is not null
              and mlbam_id is not null
            """,
            (season,),
        )
        rows = cur.fetchall()

    acc_by_id: dict[int, dict[str, Any]] = {}
    for mlbam_id, pitching in rows:
        if not pitching:
            continue
        acc_by_id[int(mlbam_id)] = merge_pitching(
            acc_by_id.get(int(mlbam_id)), pitching
        )

    return {pid: finalize_pitching(acc) for pid, acc in acc_by_id.items()}


def opp_sp_season_summary(pit_line: dict[str, Any] | None) -> dict[str, Any] | None:
    if not pit_line:
        return None
    return {
        "gs": pit_line.get("gs"),
        "fip": pit_line.get("fip"),
        "hr9": pit_line.get("hr9"),
        "bb9": pit_line.get("bb9"),
        "k9": pit_line.get("k9"),
    }


def team_batting_per_game_by_mlbam(
    conn: Any, *, season: int
) -> dict[int, dict[str, float]]:
    """Opponent lineup HR, BB, and K per game from summed player batting lines."""
    with conn.cursor() as cur:
        cur.execute(
            """
            select mlb_team_id, game_pk, batting
            from public.player_game_lines
            where season = %s
              and batting is not null
            """,
            (season,),
        )
        rows = cur.fetchall()

    hr_by_team_game: dict[int, dict[int, int]] = {}
    bb_by_team_game: dict[int, dict[int, int]] = {}
    k_by_team_game: dict[int, dict[int, int]] = {}

    for team_id, game_pk, batting in rows:
        if not batting:
            continue
        tid = int(team_id)
        gpk = int(game_pk)
        hr_by_team_game.setdefault(tid, {})[gpk] = (
            hr_by_team_game.get(tid, {}).get(gpk, 0)
            + int(batting.get("homeRuns") or 0)
        )
        bb_by_team_game.setdefault(tid, {})[gpk] = (
            bb_by_team_game.get(tid, {}).get(gpk, 0)
            + int(batting.get("baseOnBalls") or 0)
        )
        k_by_team_game.setdefault(tid, {})[gpk] = (
            k_by_team_game.get(tid, {}).get(gpk, 0)
            + int(batting.get("strikeOuts") or 0)
        )

    out: dict[int, dict[str, float]] = {}
    team_ids = set(hr_by_team_game) | set(bb_by_team_game) | set(k_by_team_game)
    for tid in team_ids:
        games = (
            hr_by_team_game.get(tid)
            or bb_by_team_game.get(tid)
            or k_by_team_game.get(tid)
            or {}
        )
        gp = len(games)
        if gp <= 0:
            continue
        out[tid] = {
            "hr_per_game": round(sum(hr_by_team_game.get(tid, {}).values()) / gp, 2),
            "bb_per_game": round(sum(bb_by_team_game.get(tid, {}).values()) / gp, 2),
            "k_per_game": round(sum(k_by_team_game.get(tid, {}).values()) / gp, 2),
        }
    return out


def attach_hitter_probable_matchups(
    cards: list[dict[str, Any]],
    *,
    cfg: AppConfig,
    conn: Any,
    season: int,
    game_date: date | None = None,
    games: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Set matchup fields on each card using the player's current MLB team
    (latest boxscore appearance, then roster sync — not PT card franchise).

    Hitters / two-way batters get today's opposing probable SP (Statcast attached separately).
    """
    if games is not None and game_date is not None:
        day = game_date
    else:
        client = MlbStatsClient(cache_dir=cfg.mlb_cache_dir, delay_s=0.05)
        if game_date is not None:
            day = game_date
            games = schedule_games_with_probables(client, date_iso=day.isoformat())
        else:
            day, games = resolve_probable_slate(cfg, client=client)
    date_iso = day.isoformat()
    opp_by_team = opponent_probables_by_team(games)
    from ptlive.api import mlb_services

    team_rpg = mlb_services.team_runs_per_game_by_team_id(season)
    from ptlive.roster.sp_pool_enrich import (
        fetch_team_ids_by_abbr,
        team_matchups_from_schedule,
    )

    matchups = team_matchups_from_schedule(games)
    opp_abbrs = sorted(
        {m["opp_abbr"] for m in matchups.values() if m.get("opp_abbr")}
    )
    abbr_to_id = fetch_team_ids_by_abbr(conn, opp_abbrs)
    from ptlive.api.mlb_services import fetch_mlb_teams_by_id
    from ptlive.api.team_run_profile import (
        _build_standings_ranks,
        _flatten_standings_teams,
        fetch_standings,
    )
    from ptlive.roster.sp_pool_enrich import _rank_to_percentile

    rpg_percentile_by_team: dict[int, int] = {}
    try:
        teams_by_id = fetch_mlb_teams_by_id(season)
        standings = fetch_standings(season, teams_by_id)
        standings_ranks = _build_standings_ranks(_flatten_standings_teams(standings))
        for tid, rank in (standings_ranks.get("runs_per_game") or {}).items():
            pct = _rank_to_percentile(rank)
            if pct is not None:
                rpg_percentile_by_team[int(tid)] = pct
    except Exception:
        rpg_percentile_by_team = {}

    probable_ids = [
        int(o["probable_mlbam_id"])
        for o in opp_by_team.values()
        if o.get("probable_mlbam_id") is not None
    ]
    hand_by_mlbam = pitch_hand_by_mlbam(conn, probable_ids)

    playing_teams = set(opp_by_team.keys())
    matched = 0

    for card in cards:
        card["matchup_date"] = date_iso
        tid = card.get("mlb_team_id")
        card["team_runs_per_game"] = (
            team_rpg.get(int(tid)) if tid is not None else None
        )
        team_abbr = (card.get("mlb_team_abbr") or "").strip()
        pos = str(card.get("position_code") or "").strip()
        is_pitcher_only = pos == "1" and not bool(card.get("is_two_way"))
        has_game = bool(team_abbr and team_abbr in playing_teams)
        card["has_game_today"] = has_game
        card["rp_opp_matchup"] = None
        card["rp_opp_runs_per_game"] = None
        card["rp_opp_rpg_percentile"] = None

        if is_pitcher_only:
            card["opp_probable_sp_mlbam_id"] = None
            card["opp_probable_sp_name"] = None
            card["opp_probable_sp_hand"] = None
            card["game_pk_today"] = None
            card["game_status_today"] = None
            if has_game:
                mu = matchups.get(team_abbr) or {}
                card["rp_opp_matchup"] = mu.get("matchup_label")
                opp_abbr = mu.get("opp_abbr")
                opp_tid = abbr_to_id.get(opp_abbr or "")
                if opp_tid is not None:
                    oid = int(opp_tid)
                    card["rp_opp_runs_per_game"] = team_rpg.get(oid)
                    card["rp_opp_rpg_percentile"] = rpg_percentile_by_team.get(oid)
            continue

        if not has_game:
            card["opp_probable_sp_mlbam_id"] = None
            card["opp_probable_sp_name"] = None
            card["opp_probable_sp_hand"] = None
            card["game_pk_today"] = None
            card["game_status_today"] = None
            continue

        opp = opp_by_team.get(team_abbr) or {}
        pid = opp.get("probable_mlbam_id")
        card["opp_probable_sp_name"] = opp.get("probable_name")
        card["opp_probable_sp_mlbam_id"] = int(pid) if pid is not None else None
        card["game_pk_today"] = opp.get("game_pk")
        card["game_status_today"] = opp.get("game_status")
        card["opp_probable_sp_hand"] = (
            hand_by_mlbam.get(int(pid)) or opp.get("probable_pitch_hand")
            if pid is not None
            else opp.get("probable_pitch_hand")
        )
        if pid is not None:
            matched += 1

    return {
        "matchup_date": date_iso,
        "schedule_games": len(games),
        "teams_playing": len(playing_teams),
        "probables_announced": sum(
            1 for o in opp_by_team.values() if o.get("probable_mlbam_id")
        ),
        "hitters_with_matchup": matched,
    }
