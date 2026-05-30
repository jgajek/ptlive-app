"""Recent per-game PP log for player card detail."""

from __future__ import annotations

import statistics
from collections import defaultdict
from typing import Any

from ptlive.api.player_live_team import resolve_live_mlb_team_id
from ptlive.roster.daily_pp import columns_for_mode
from ptlive.roster.game_status import is_game_in_progress
from ptlive.roster.rules import is_two_way_player
from ptlive.roster.scoring import (
    batter_game_stat_counts,
    batter_plate_appearances,
    pitcher_game_stat_counts,
    score_batter_game,
    score_pitcher_game,
)


def card_pp_display_kind(card: dict[str, Any]) -> str:
    """hitter | sp | rp | two_way"""
    tw = is_two_way_player(
        is_two_way=bool(card.get("is_two_way")),
        brefid=card.get("brefid"),
    )
    if tw:
        return "two_way"
    pos = str(card.get("position_code") or "").strip()
    if pos != "1":
        return "hitter"
    sub = str(card.get("pitcher_subtype") or "").strip().upper()
    return "sp" if sub == "SP" else "rp"


def _pp_view_to_mode(view: str) -> tuple[str, int]:
    if view == "hitter":
        return "batter", 7
    if view == "sp":
        return "sp", 5
    if view == "rp":
        return "rp_combined", 5
    raise ValueError(f"Unknown PP view: {view}")


def _round_breakdown(b: dict[str, float]) -> dict[str, float]:
    return {k: round(v, 2) for k, v in b.items()}


def _matchup_label(team_side: str, away_abbr: str, home_abbr: str) -> tuple[str, str]:
    side = str(team_side or "").lower()
    if side == "home":
        opp = str(away_abbr or "")
        return opp, f"vs {opp}" if opp else "—"
    opp = str(home_abbr or "")
    return opp, f"@ {opp}" if opp else "—"


def _scheduled_instant_iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    text = str(value).strip()
    return text or None


def _sort_pp_games_chronological(games: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Oldest → newest; use start time for doubleheaders (game_pk is not reliable)."""
    return sorted(
        games,
        key=lambda g: (
            str(g.get("game_date") or ""),
            str(g.get("scheduled_instant") or ""),
            int(g.get("game_pk") or 0),
        ),
    )


def _pitcher_had_bf(pitching: dict[str, Any] | None) -> bool:
    if not pitching:
        return False
    return int(pitching.get("battersFaced") or 0) > 0


def _batter_had_pa(batting: dict[str, Any] | None) -> bool:
    if not batting:
        return False
    pa = int(batting.get("plateAppearances") or 0)
    if pa > 0:
        return True
    ab = int(batting.get("atBats") or 0)
    if ab > 0:
        return True
    for key in ("baseOnBalls", "hitByPitch", "sacBunts", "sacFlies", "catcherInterference"):
        if int(batting.get(key) or 0) > 0:
            return True
    return False


def _pitch_count(pitching: dict[str, Any]) -> int:
    for key in ("pitchesThrown", "numberOfPitches"):
        raw = pitching.get(key)
        if raw is not None and raw != "":
            return int(raw)
    return 0


def _game_pp_meta(
    batting: dict[str, Any] | None,
    pitching: dict[str, Any] | None,
    scoring_mode: str,
) -> dict[str, Any]:
    """Per-game stat counts and volume for PP breakdown tooltips."""
    out: dict[str, Any] = {}
    if scoring_mode == "batter" and batting:
        counts = batter_game_stat_counts(batting)
        if counts:
            out["stat_counts"] = counts
        pa = batter_plate_appearances(batting)
        if pa:
            out["plate_appearances"] = pa
        return out
    if pitching and scoring_mode in ("sp", "rp_combined"):
        counts = pitcher_game_stat_counts(pitching)
        if counts:
            out["stat_counts"] = counts
        bf = int(pitching.get("battersFaced") or 0)
        if bf:
            out["plate_appearances"] = bf
        pc = _pitch_count(pitching)
        if pc:
            out["pitches_thrown"] = pc
    return out


def _score_line(
    batting: dict[str, Any] | None,
    pitching: dict[str, Any] | None,
    *,
    mode: str,
) -> tuple[float, dict[str, float], str] | None:
    if mode == "batter":
        if not batting or not _batter_had_pa(batting):
            return None
        scored = score_batter_game(batting)
        return scored.points, scored.breakdown, "batter"
    if not pitching or not _pitcher_had_bf(pitching):
        return None
    scored = score_pitcher_game(pitching)
    if scored is None:
        return None
    if mode == "sp" and scored.role != "SP":
        return None
    scoring_mode = "sp" if scored.role == "SP" else "rp_combined"
    return scored.points, scored.breakdown, scoring_mode


def compute_season_summary(pp_values: list[float]) -> dict[str, Any]:
    """Mean / median / max / per-game PP across qualified season appearances."""
    if not pp_values:
        return {
            "mean_pp": None,
            "median_pp": None,
            "max_pp": None,
            "total_pp": None,
            "pp_per_game": None,
            "qualified_games": 0,
        }
    mean_pp = statistics.fmean(pp_values)
    median_pp = statistics.median(pp_values)
    max_pp = max(pp_values)
    total_pp = sum(pp_values)
    return {
        "mean_pp": round(mean_pp, 1),
        "median_pp": round(float(median_pp), 1),
        "max_pp": round(max_pp, 1),
        "total_pp": round(total_pp, 1),
        "pp_per_game": round(mean_pp, 1),
        "qualified_games": len(pp_values),
    }


def _fetch_player_season_line_rows(
    conn: Any,
    *,
    season: int,
    mlbam_id: int,
) -> list[tuple[Any, ...]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select
              pgl.game_pk,
              pgl.game_date,
              pgl.batting,
              pgl.pitching,
              pgl.team_side,
              away.abbreviation as away_abbr,
              away.name as away_name,
              home.abbreviation as home_abbr,
              home.name as home_name,
              g.abstract_game_state,
              g.detailed_state,
              g.scheduled_instant
            from public.player_game_lines pgl
            join public.games g on g.game_pk = pgl.game_pk
            join public.teams away on away.mlb_team_id = g.away_team_id
            join public.teams home on home.mlb_team_id = g.home_team_id
            where pgl.season = %s
              and pgl.mlbam_id = %s
            order by pgl.game_date desc, g.scheduled_instant desc nulls last, pgl.game_pk desc
            """,
            (season, mlbam_id),
        )
        return cur.fetchall()


def _score_season_lines_to_pp_totals(
    rows: list[tuple[Any, Any]],
    *,
    mode: str,
) -> list[float]:
    totals: list[float] = []
    for batting, pitching in rows:
        scored = _score_line(batting, pitching, mode=mode)
        if scored is None:
            continue
        totals.append(round(float(scored[0]), 2))
    return totals


def fetch_season_lines_by_mlbam(
    conn: Any,
    *,
    season: int,
    mlbam_ids: list[int],
) -> dict[int, list[tuple[Any, Any]]]:
    """Batting + pitching lines per player for one season (single query)."""
    if not mlbam_ids:
        return {}
    by_player: dict[int, list[tuple[Any, Any]]] = defaultdict(list)
    with conn.cursor() as cur:
        cur.execute(
            """
            select mlbam_id, batting, pitching
            from public.player_game_lines
            where season = %s
              and mlbam_id = any(%s::int[])
            """,
            (season, mlbam_ids),
        )
        for mlbam_id, batting, pitching in cur.fetchall():
            by_player[int(mlbam_id)].append((batting, pitching))
    return dict(by_player)


def collect_season_pp_totals_bulk(
    conn: Any,
    *,
    season: int,
    mlbam_ids: list[int],
    view: str,
    lines_by_mlbam: dict[int, list[tuple[Any, Any]]] | None = None,
) -> dict[int, list[float]]:
    """PP per qualified season game for many players in one boxscore scan."""
    if not mlbam_ids:
        return {}
    mode, _ = _pp_view_to_mode(view)
    if lines_by_mlbam is None:
        lines_by_mlbam = fetch_season_lines_by_mlbam(
            conn, season=season, mlbam_ids=mlbam_ids
        )
    return {
        mid: _score_season_lines_to_pp_totals(lines_by_mlbam.get(mid, []), mode=mode)
        for mid in mlbam_ids
    }


def season_pp_summaries_bulk(
    conn: Any,
    *,
    season: int,
    mlbam_ids: list[int],
    view: str,
    lines_by_mlbam: dict[int, list[tuple[Any, Any]]] | None = None,
) -> dict[int, dict[str, Any]]:
    """``compute_season_summary`` per ``mlbam_id`` for the given PP view."""
    totals_by_id = collect_season_pp_totals_bulk(
        conn,
        season=season,
        mlbam_ids=mlbam_ids,
        view=view,
        lines_by_mlbam=lines_by_mlbam,
    )
    return {
        mid: compute_season_summary(totals_by_id.get(mid, []))
        for mid in mlbam_ids
    }


_EMPTY_SEASON_SUMMARY = compute_season_summary([])


def attach_builder_season_pp_summaries(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
) -> None:
    """
    Set batter / SP / RP season PP summaries on all cards.

    Uses precomputed rows in ``player_season_pp_summaries`` when present for the
    season; otherwise falls back to a live boxscore scan (local dev).
    """
    from ptlive.roster.batter_pool_enrich import _is_batter_pool_card
    from ptlive.roster.rp_pool_enrich import _is_rp_pool_card
    from ptlive.roster.sp_pool_enrich import _is_sp_card
    from ptlive.season_pp import store

    batter_ids: list[int] = []
    sp_ids: list[int] = []
    rp_ids: list[int] = []
    for card in cards:
        mid = card.get("mlbam_id")
        if mid is None:
            continue
        mid_int = int(mid)
        if _is_batter_pool_card(card):
            batter_ids.append(mid_int)
        if _is_sp_card(card):
            sp_ids.append(mid_int)
        if _is_rp_pool_card(card):
            rp_ids.append(mid_int)

    all_ids = sorted(set(batter_ids) | set(sp_ids) | set(rp_ids))

    if store.season_has_precomputed_rows(conn, season=season):
        precomputed = store.fetch_summaries_bulk(
            conn, season=season, mlbam_ids=all_ids
        )
        for card in cards:
            card.setdefault("batter_pp_season", None)
            card.setdefault("sp_pp_season", None)
            card.setdefault("rp_pp_season", None)
            mid = card.get("mlbam_id")
            if mid is None:
                continue
            mid_int = int(mid)
            if _is_batter_pool_card(card):
                card["batter_pp_season"] = precomputed.get(
                    (mid_int, "hitter"), _EMPTY_SEASON_SUMMARY
                )
            if _is_sp_card(card):
                card["sp_pp_season"] = precomputed.get(
                    (mid_int, "sp"), _EMPTY_SEASON_SUMMARY
                )
            if _is_rp_pool_card(card):
                card["rp_pp_season"] = precomputed.get(
                    (mid_int, "rp"), _EMPTY_SEASON_SUMMARY
                )
        return

    lines_by_mlbam = fetch_season_lines_by_mlbam(conn, season=season, mlbam_ids=all_ids)

    batter_summaries = season_pp_summaries_bulk(
        conn,
        season=season,
        mlbam_ids=sorted(set(batter_ids)),
        view="hitter",
        lines_by_mlbam=lines_by_mlbam,
    )
    sp_summaries = season_pp_summaries_bulk(
        conn,
        season=season,
        mlbam_ids=sorted(set(sp_ids)),
        view="sp",
        lines_by_mlbam=lines_by_mlbam,
    )
    rp_summaries = season_pp_summaries_bulk(
        conn,
        season=season,
        mlbam_ids=sorted(set(rp_ids)),
        view="rp",
        lines_by_mlbam=lines_by_mlbam,
    )

    for card in cards:
        card.setdefault("batter_pp_season", None)
        card.setdefault("sp_pp_season", None)
        card.setdefault("rp_pp_season", None)
        mid = card.get("mlbam_id")
        if mid is None:
            continue
        mid_int = int(mid)
        if _is_batter_pool_card(card):
            card["batter_pp_season"] = batter_summaries.get(mid_int, _EMPTY_SEASON_SUMMARY)
        if _is_sp_card(card):
            card["sp_pp_season"] = sp_summaries.get(mid_int, _EMPTY_SEASON_SUMMARY)
        if _is_rp_pool_card(card):
            card["rp_pp_season"] = rp_summaries.get(mid_int, _EMPTY_SEASON_SUMMARY)


def collect_season_pp_totals(
    conn: Any,
    *,
    season: int,
    mlbam_id: int,
    view: str,
) -> list[float]:
    """PP per qualified season game (≥1 PA for hitters, ≥1 BF for pitchers)."""
    bulk = collect_season_pp_totals_bulk(
        conn, season=season, mlbam_ids=[mlbam_id], view=view
    )
    return bulk.get(mlbam_id, [])


def _fetch_opp_starters_by_side(
    conn: Any,
    game_pks: list[int],
) -> dict[tuple[int, str], tuple[str | None, int | None]]:
    """Map (game_pk, player_team_side) -> opposing starter."""
    if not game_pks:
        return {}
    with conn.cursor() as cur:
        cur.execute(
            """
            select
              pgl.game_pk,
              pgl.team_side,
              pgl.mlbam_id,
              coalesce(p.full_name, pgl.boxscore_name) as sp_name
            from public.player_game_lines pgl
            left join public.players p on p.mlbam_id = pgl.mlbam_id
            where pgl.game_pk = any(%s)
              and pgl.pitching is not null
              and coalesce((pgl.pitching->>'gamesStarted')::int, 0) >= 1
            """,
            (game_pks,),
        )
        by_game: dict[int, dict[str, tuple[str | None, int | None]]] = {}
        for game_pk, team_side, mlbam_id, sp_name in cur.fetchall():
            gpk = int(game_pk)
            side = str(team_side or "").lower()
            by_game.setdefault(gpk, {})[side] = (
                str(sp_name).strip() if sp_name else None,
                int(mlbam_id) if mlbam_id is not None else None,
            )

    out: dict[tuple[int, str], tuple[str | None, int | None]] = {}
    for gpk, sides in by_game.items():
        for player_side in ("away", "home"):
            opp_side = "home" if player_side == "away" else "away"
            out[(gpk, player_side)] = sides.get(opp_side, (None, None))
    return out


def _fetch_team_games(
    conn: Any,
    *,
    season: int,
    mlb_team_id: int,
    limit: int,
) -> list[tuple[Any, ...]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select
              g.game_pk,
              g.game_date,
              g.home_team_id,
              g.away_team_id,
              away.abbreviation as away_abbr,
              away.name as away_name,
              home.abbreviation as home_abbr,
              home.name as home_name,
              g.abstract_game_state,
              g.detailed_state,
              g.scheduled_instant
            from public.games g
            join public.teams away on away.mlb_team_id = g.away_team_id
            join public.teams home on home.mlb_team_id = g.home_team_id
            where g.season = %s
              and (g.home_team_id = %s or g.away_team_id = %s)
            order by g.game_date desc, g.scheduled_instant desc nulls last, g.game_pk desc
            limit %s
            """,
            (season, mlb_team_id, mlb_team_id, limit),
        )
        return cur.fetchall()


def _fetch_player_lines_for_games(
    conn: Any,
    *,
    season: int,
    mlbam_id: int,
    game_pks: list[int],
) -> dict[int, tuple[Any, ...]]:
    if not game_pks:
        return {}
    with conn.cursor() as cur:
        cur.execute(
            """
            select game_pk, batting, pitching, team_side
            from public.player_game_lines
            where season = %s
              and mlbam_id = %s
              and game_pk = any(%s)
            """,
            (season, mlbam_id, game_pks),
        )
        return {int(row[0]): row for row in cur.fetchall()}


def _build_hitter_game_entry(
    *,
    game_pk: int,
    game_date: Any,
    team_side: str,
    away_abbr: str,
    home_abbr: str,
    away_name: str,
    home_name: str,
    game_state: Any,
    batting: dict[str, Any] | None,
    opp_sp_name: str | None,
    opp_sp_mlbam_id: int | None,
    scheduled_instant: Any = None,
    detailed_state: Any = None,
) -> dict[str, Any]:
    side_key = str(team_side).lower()
    opp_abbr, matchup = _matchup_label(side_key, str(away_abbr), str(home_abbr))
    opp_name = str(away_name if side_key == "home" else home_name or "")
    start_iso = _scheduled_instant_iso(scheduled_instant)

    if batting and _batter_had_pa(batting):
        scored = score_batter_game(batting)
        entry: dict[str, Any] = {
            "game_pk": int(game_pk),
            "game_date": game_date.isoformat()
            if hasattr(game_date, "isoformat")
            else str(game_date),
            "scheduled_instant": start_iso,
            "opponent_abbr": opp_abbr or None,
            "opponent_name": opp_name or None,
            "matchup": matchup,
            "opp_sp_name": opp_sp_name,
            "opp_sp_mlbam_id": opp_sp_mlbam_id,
            "pp_total": round(float(scored.points), 2),
            "breakdown": _round_breakdown(dict(scored.breakdown)),
            "columns": columns_for_mode("batter"),
            "scoring_mode": "batter",
            "has_live_game": is_game_in_progress(game_state, detailed_state),
            "did_not_play": False,
        }
        entry.update(_game_pp_meta(batting, None, "batter"))
        return entry

    return {
        "game_pk": int(game_pk),
        "game_date": game_date.isoformat()
        if hasattr(game_date, "isoformat")
        else str(game_date),
        "scheduled_instant": start_iso,
        "opponent_abbr": opp_abbr or None,
        "opponent_name": opp_name or None,
        "matchup": matchup,
        "opp_sp_name": opp_sp_name,
        "opp_sp_mlbam_id": opp_sp_mlbam_id,
        "pp_total": 0.0,
        "breakdown": {},
        "columns": columns_for_mode("batter"),
        "scoring_mode": "batter",
        "has_live_game": is_game_in_progress(game_state, detailed_state),
        "did_not_play": True,
    }


def fetch_hitter_pp_game_log(
    conn: Any,
    *,
    season: int,
    mlbam_id: int,
    mlb_team_id: int | None,
    limit: int = 7,
) -> dict[str, Any]:
    if mlb_team_id is not None:
        team_rows = _fetch_team_games(conn, season=season, mlb_team_id=mlb_team_id, limit=limit)
        game_pks = [int(r[0]) for r in team_rows]
        player_lines = _fetch_player_lines_for_games(
            conn, season=season, mlbam_id=mlbam_id, game_pks=game_pks
        )
        starters_by_game_side = _fetch_opp_starters_by_side(conn, game_pks)

        games: list[dict[str, Any]] = []
        for (
            game_pk,
            game_date,
            home_team_id,
            away_team_id,
            away_abbr,
            away_name,
            home_abbr,
            home_name,
            game_state,
            detailed_state,
            scheduled_instant,
        ) in team_rows:
            gpk = int(game_pk)
            if int(home_team_id) == mlb_team_id:
                team_side = "home"
            else:
                team_side = "away"
            side_key = team_side.lower()
            pgl = player_lines.get(gpk)
            batting = pgl[1] if pgl else None
            opp_sp_name, opp_sp_mlbam_id = starters_by_game_side.get(
                (gpk, side_key),
                (None, None),
            )
            games.append(
                _build_hitter_game_entry(
                    game_pk=gpk,
                    game_date=game_date,
                    team_side=team_side,
                    away_abbr=str(away_abbr),
                    home_abbr=str(home_abbr),
                    away_name=str(away_name or ""),
                    home_name=str(home_name or ""),
                    game_state=game_state,
                    batting=batting,
                    opp_sp_name=opp_sp_name,
                    opp_sp_mlbam_id=opp_sp_mlbam_id,
                    scheduled_instant=scheduled_instant,
                    detailed_state=detailed_state,
                )
            )

        games = _sort_pp_games_chronological(games)
        period_total = round(
            sum(g["pp_total"] for g in games if not g.get("did_not_play")),
            2,
        )
        season_summary = compute_season_summary(
            collect_season_pp_totals(
                conn, season=season, mlbam_id=mlbam_id, view="hitter"
            )
        )
        return {
            "view": "hitter",
            "mode": "batter",
            "limit": limit,
            "games": games,
            "period_total": period_total,
            "game_count": len(games),
            "season_summary": season_summary,
        }

    return fetch_player_pp_game_log(
        conn, season=season, mlbam_id=mlbam_id, view="hitter"
    )


def fetch_player_pp_game_log(
    conn: Any,
    *,
    season: int,
    mlbam_id: int,
    view: str,
) -> dict[str, Any]:
    mode, limit = _pp_view_to_mode(view)

    raw_rows = _fetch_player_season_line_rows(conn, season=season, mlbam_id=mlbam_id)
    season_summary = compute_season_summary(
        collect_season_pp_totals(conn, season=season, mlbam_id=mlbam_id, view=view)
    )

    game_pks = [int(r[0]) for r in raw_rows]
    starters_by_game_side = _fetch_opp_starters_by_side(conn, game_pks)

    games: list[dict[str, Any]] = []
    for (
        game_pk,
        game_date,
        batting,
        pitching,
        team_side,
        away_abbr,
        away_name,
        home_abbr,
        home_name,
        game_state,
        detailed_state,
        scheduled_instant,
    ) in raw_rows:
        scored = _score_line(batting, pitching, mode=mode)
        if scored is None:
            continue
        total, breakdown, scoring_mode = scored
        side_key = str(team_side).lower()
        opp_abbr, matchup = _matchup_label(side_key, str(away_abbr), str(home_abbr))
        opp_name = str(away_name if side_key == "home" else home_name or "")
        opp_sp_name, opp_sp_mlbam_id = starters_by_game_side.get(
            (int(game_pk), side_key),
            (None, None),
        )

        entry: dict[str, Any] = {
            "game_pk": int(game_pk),
            "game_date": game_date.isoformat()
            if hasattr(game_date, "isoformat")
            else str(game_date),
            "scheduled_instant": _scheduled_instant_iso(scheduled_instant),
            "opponent_abbr": opp_abbr or None,
            "opponent_name": opp_name or None,
            "matchup": matchup,
            "opp_sp_name": opp_sp_name,
            "opp_sp_mlbam_id": opp_sp_mlbam_id,
            "pp_total": round(float(total), 2),
            "breakdown": _round_breakdown(dict(breakdown)),
            "columns": columns_for_mode(scoring_mode),
            "scoring_mode": scoring_mode,
            "has_live_game": is_game_in_progress(game_state, detailed_state),
            "did_not_play": False,
        }
        entry.update(_game_pp_meta(batting, pitching, scoring_mode))
        games.append(entry)
        if len(games) >= limit:
            break

    games = _sort_pp_games_chronological(games)
    period_total = round(sum(g["pp_total"] for g in games), 2)
    return {
        "view": view,
        "mode": mode,
        "limit": limit,
        "games": games,
        "period_total": period_total,
        "game_count": len(games),
        "season_summary": season_summary,
    }


def build_player_pp_performance(
    conn: Any,
    card: dict[str, Any],
    *,
    season: int,
) -> dict[str, Any]:
    kind = card_pp_display_kind(card)
    mlbam = card.get("mlbam_id")
    if mlbam is None:
        return {
            "kind": kind,
            "default_view": "hitter",
            "available_views": [],
        }

    available: list[str] = []
    payload: dict[str, Any] = {
        "kind": kind,
        "default_view": "hitter",
        "available_views": available,
    }

    mlb_team_id = card.get("mlb_team_id")
    team_id = resolve_live_mlb_team_id(
        conn,
        season=season,
        mlbam_id=int(mlbam),
        roster_team_id=int(mlb_team_id) if mlb_team_id is not None else None,
    )

    if kind == "two_way":
        available.extend(["hitter", "sp"])
        payload["hitter"] = fetch_hitter_pp_game_log(
            conn, season=season, mlbam_id=int(mlbam), mlb_team_id=team_id
        )
        payload["sp"] = fetch_player_pp_game_log(
            conn, season=season, mlbam_id=int(mlbam), view="sp"
        )
        payload["default_view"] = "hitter"
    elif kind == "hitter":
        available.append("hitter")
        payload["hitter"] = fetch_hitter_pp_game_log(
            conn, season=season, mlbam_id=int(mlbam), mlb_team_id=team_id
        )
        payload["default_view"] = "hitter"
    elif kind == "sp":
        available.append("sp")
        payload["sp"] = fetch_player_pp_game_log(
            conn, season=season, mlbam_id=int(mlbam), view="sp"
        )
        payload["default_view"] = "sp"
    else:
        available.append("rp")
        payload["rp"] = fetch_player_pp_game_log(
            conn, season=season, mlbam_id=int(mlbam), view="rp"
        )
        payload["default_view"] = "rp"

    payload["available_views"] = available
    return payload
