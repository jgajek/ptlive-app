"""Starting-pitcher pool context for roster builder (matchups, season PP, odds)."""

from __future__ import annotations

from datetime import date
from typing import Any

from ptlive.api.projections_service import _build_props_by_lookup, _compute_pp, _fetch_props_rows
from ptlive.api.mlb_services import team_runs_per_game_by_team_id
from ptlive.api.mlb_services import fetch_mlb_teams_by_id
from ptlive.api.team_run_profile import (
    _build_standings_ranks,
    _flatten_standings_teams,
    fetch_standings,
)
from ptlive.api.team_ranks import (
    build_mlb_team_stat_ranks,
    fetch_team_hitting_values_by_id,
    rank_team_stat_per_game,
)
from ptlive.config import AppConfig
from ptlive.mlb_api import MlbStatsClient
from ptlive.player_names import join_lookup_name
from ptlive.roster.daily_pp import scoring_day_et
from ptlive.roster.probable_matchups import (
    schedule_games_with_probables,
    team_probable_starters_by_team,
)
from ptlive.roster.rules import is_sp_pool_card


def _is_sp_card(card: dict[str, Any]) -> bool:
    return is_sp_pool_card(
        position_code=str(card.get("position_code") or ""),
        pitcher_subtype=card.get("pitcher_subtype"),
        is_two_way=bool(card.get("is_two_way")),
        brefid=card.get("brefid"),
    )


def _hitting_rate_per_game(
    vals: dict[str, float | None], stat_key: str
) -> float | None:
    gp = vals.get("gamesPlayed")
    total = vals.get(stat_key)
    if gp is None or gp <= 0 or total is None:
        return None
    return float(total) / float(gp)


def _rank_to_percentile(rank: int | None, *, total: int = 30) -> int | None:
    if rank is None or rank < 1 or total < 2:
        return None
    clamped = min(total, max(1, rank))
    return round(((total - clamped) / (total - 1)) * 100)


def _team_abbr_from_slot(slot: dict[str, Any]) -> str:
    team = slot.get("team") or {}
    return str(team.get("abbreviation") or team.get("teamName") or "").strip()


def team_matchups_from_schedule(games: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Team abbr -> opponent abbr, home/away, and display label."""
    out: dict[str, dict[str, Any]] = {}
    for game in games:
        teams = game.get("teams") or {}
        away = teams.get("away") or {}
        home = teams.get("home") or {}
        away_abbr = _team_abbr_from_slot(away)
        home_abbr = _team_abbr_from_slot(home)
        if away_abbr:
            out[away_abbr] = {
                "opp_abbr": home_abbr or None,
                "is_home": False,
                "matchup_label": f"@ {home_abbr}" if home_abbr else None,
            }
        if home_abbr:
            out[home_abbr] = {
                "opp_abbr": away_abbr or None,
                "is_home": True,
                "matchup_label": f"vs {away_abbr}" if away_abbr else None,
            }
    return out


def fetch_team_ids_by_abbr(conn: Any, abbrs: list[str]) -> dict[str, int]:
    if not abbrs:
        return {}
    with conn.cursor() as cur:
        cur.execute(
            """
            select abbreviation, mlb_team_id
            from public.teams
            where abbreviation = any(%s)
            """,
            (abbrs,),
        )
        return {str(row[0]).strip(): int(row[1]) for row in cur.fetchall() if row[0]}


def attach_odds_sp_pp(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    prop_date: date,
) -> int:
    """Set ``odds_pp_sp`` on SP cards with Odds API starter props."""
    rows = _fetch_props_rows(conn, prop_date)
    props_by_key = _build_props_by_lookup(rows)
    attached = 0
    for card in cards:
        card["odds_pp_sp"] = None
        if not _is_sp_card(card):
            continue
        key = join_lookup_name(card.get("player_name") or "")
        if not key:
            continue
        matched = [r for r in props_by_key.get(key, []) if (r.get("role") or "") == "SP"]
        if not matched:
            continue
        best_pp: float | None = None
        for prop_row in matched:
            if not prop_row.get("has_required_markets"):
                continue
            pp = _compute_pp(prop_row, role="SP")
            total = float(pp.get("total_pp") or 0)
            if best_pp is None or total > best_pp:
                best_pp = total
        if best_pp is None:
            for prop_row in matched:
                pp = _compute_pp(prop_row, role="SP")
                total = float(pp.get("total_pp") or 0)
                if total > 0 and (best_pp is None or total > best_pp):
                    best_pp = total
        if best_pp is not None and best_pp > 0:
            card["odds_pp_sp"] = round(best_pp, 2)
            attached += 1
    return attached


def attach_sp_pool_context(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    cfg: AppConfig,
    season: int,
    slate_date: date | None = None,
    games: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Enrich SP / two-way starter cards with season PP, odds, and opponent offense.
    """
    day = slate_date or scoring_day_et()
    if games is None:
        mlb = MlbStatsClient(cache_dir=cfg.mlb_cache_dir, delay_s=0.05)
        games = schedule_games_with_probables(mlb, date_iso=day.isoformat())

    matchups = team_matchups_from_schedule(games)
    probables_by_team = team_probable_starters_by_team(games)
    team_rpg = team_runs_per_game_by_team_id(season)

    all_stat_ranks: dict[str, dict[int, dict[str, int]]] | None = None
    hitting_values: dict[int, dict[str, float | None]] = {}
    rpg_percentile_by_team: dict[int, int] = {}
    try:
        client = MlbStatsClient(cache_dir=cfg.mlb_cache_dir, delay_s=0.05)
        all_stat_ranks = build_mlb_team_stat_ranks(client, season)
        hitting_values = fetch_team_hitting_values_by_id(client, season)
        teams_by_id = fetch_mlb_teams_by_id(season)
        standings = fetch_standings(season, teams_by_id)
        standings_ranks = _build_standings_ranks(_flatten_standings_teams(standings))
        for tid, rank in (standings_ranks.get("runs_per_game") or {}).items():
            pct = _rank_to_percentile(rank)
            if pct is not None:
                rpg_percentile_by_team[int(tid)] = pct
    except Exception:
        all_stat_ranks = None
        hitting_values = {}
    hitting_ranks = (all_stat_ranks or {}).get("hitting") or {}
    hr_per_game_ranks = rank_team_stat_per_game(
        hitting_values, stat_key="homeRuns", higher_is_better=True
    )
    so_per_game_ranks = rank_team_stat_per_game(
        hitting_values, stat_key="strikeOuts", higher_is_better=False
    )

    opp_abbrs = sorted(
        {m["opp_abbr"] for m in matchups.values() if m.get("opp_abbr")}
    )
    abbr_to_id = fetch_team_ids_by_abbr(conn, opp_abbrs)

    sp_cards = [c for c in cards if _is_sp_card(c)]

    pp_summaries = sum(
        1
        for card in sp_cards
        if (card.get("sp_pp_season") or {}).get("qualified_games")
    )

    odds_attached = attach_odds_sp_pp(conn, cards, prop_date=day)

    probable_starters = 0
    with_matchup = 0
    for card in cards:
        card.setdefault("sp_pp_season", None)
        card["is_probable_starter_on_slate"] = None
        if not _is_sp_card(card):
            card["sp_opp_matchup"] = None
            card["sp_opp_abbr"] = None
            card["sp_opp_runs_per_game"] = None
            card["sp_opp_rpg_percentile"] = None
            card["sp_opp_ops"] = None
            card["sp_opp_ops_percentile"] = None
            card["sp_opp_hr"] = None
            card["sp_opp_hr_percentile"] = None
            card["sp_opp_so"] = None
            card["sp_opp_so_percentile"] = None
            continue

        team_abbr = (card.get("mlb_team_abbr") or "").strip()
        mlbam = card.get("mlbam_id")
        team_probable = probables_by_team.get(team_abbr) or {}
        probable_id = team_probable.get("probable_mlbam_id")
        card["is_probable_starter_on_slate"] = bool(
            mlbam is not None
            and probable_id is not None
            and int(mlbam) == int(probable_id)
        )
        if card["is_probable_starter_on_slate"]:
            probable_starters += 1

        mu = matchups.get(team_abbr) or {}
        opp_abbr = mu.get("opp_abbr")
        card["sp_opp_matchup"] = mu.get("matchup_label")
        card["sp_opp_abbr"] = opp_abbr

        opp_tid = abbr_to_id.get(opp_abbr or "")
        if opp_tid is not None:
            card["sp_opp_runs_per_game"] = team_rpg.get(opp_tid)
            card["sp_opp_rpg_percentile"] = rpg_percentile_by_team.get(opp_tid)
            opp_ranks = hitting_ranks.get(opp_tid) or {}
            opp_vals = hitting_values.get(opp_tid) or {}
            card["sp_opp_ops"] = opp_vals.get("ops")
            card["sp_opp_ops_percentile"] = _rank_to_percentile(opp_ranks.get("ops"))
            card["sp_opp_hr"] = _hitting_rate_per_game(opp_vals, "homeRuns")
            card["sp_opp_hr_percentile"] = _rank_to_percentile(
                hr_per_game_ranks.get(opp_tid)
            )
            card["sp_opp_so"] = _hitting_rate_per_game(opp_vals, "strikeOuts")
            card["sp_opp_so_percentile"] = _rank_to_percentile(
                so_per_game_ranks.get(opp_tid)
            )
            if card.get("sp_opp_matchup"):
                with_matchup += 1
        else:
            card["sp_opp_runs_per_game"] = None
            card["sp_opp_rpg_percentile"] = None
            card["sp_opp_ops"] = None
            card["sp_opp_ops_percentile"] = None
            card["sp_opp_hr"] = None
            card["sp_opp_hr_percentile"] = None
            card["sp_opp_so"] = None
            card["sp_opp_so_percentile"] = None

    return {
        "slate_date": day.isoformat(),
        "sp_cards": len(sp_cards),
        "pp_season_attached": pp_summaries,
        "odds_attached": odds_attached,
        "probable_starters": probable_starters,
        "with_opp_matchup": with_matchup,
    }
