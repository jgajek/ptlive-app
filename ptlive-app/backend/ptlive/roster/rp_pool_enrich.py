"""Relief pool context: recent workload and team Vegas lines."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from ptlive.api.projections_service import _build_props_by_lookup, _compute_pp, _fetch_props_rows
from ptlive.odds_api.game_lines import _consensus_h2h_probs
from ptlive.player_names import join_lookup_name
from ptlive.roster.daily_pp import scoring_day_et


def _pitcher_appeared(pitching: dict[str, Any] | None) -> bool:
    if not pitching or not isinstance(pitching, dict):
        return False
    if int(pitching.get("gamesPitched") or 0) >= 1:
        return True
    ip = str(pitching.get("inningsPitched") or "0").strip()
    return ip not in ("", "0", "0.0")


def fetch_pitch_dates_by_mlbam(
    conn: Any,
    *,
    season: int,
    mlbam_ids: list[int],
    start: date,
    end: date,
) -> dict[int, set[str]]:
    """Map mlbam_id -> set of ISO dates with a pitching appearance."""
    if not mlbam_ids:
        return {}
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select mlbam_id, game_date, pitching
                from public.player_game_lines
                where season = %s
                  and mlbam_id = any(%s)
                  and game_date >= %s
                  and game_date <= %s
                  and pitching is not null
                """,
                (season, mlbam_ids, start, end),
            )
            rows = cur.fetchall()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {}
            raise

    out: dict[int, set[str]] = {}
    for mlbam_id, game_date, pitching in rows:
        if not _pitcher_appeared(pitching):
            continue
        day = (
            game_date.isoformat()
            if hasattr(game_date, "isoformat")
            else str(game_date)
        )
        out.setdefault(int(mlbam_id), set()).add(day)
    return out


def _is_rp_pool_card(card: dict[str, Any]) -> bool:
    pos = str(card.get("position_code") or "").strip()
    if pos != "1" or bool(card.get("is_two_way")):
        return False
    sub = str(card.get("pitcher_subtype") or "").strip().upper()
    return sub != "SP"


def attach_odds_rp_pp(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    prop_date: date,
) -> int:
    """Set ``odds_pp_rp`` on RP cards with Odds API reliever props."""
    rows = _fetch_props_rows(conn, prop_date)
    props_by_key = _build_props_by_lookup(rows)
    attached = 0
    for card in cards:
        card["odds_pp_rp"] = None
        if not _is_rp_pool_card(card):
            continue
        key = join_lookup_name(card.get("player_name") or "")
        if not key:
            continue
        matched = [r for r in props_by_key.get(key, []) if (r.get("role") or "") == "RP"]
        if not matched:
            continue
        best_pp: float | None = None
        for prop_row in matched:
            if not prop_row.get("has_required_markets"):
                continue
            pp = _compute_pp(prop_row, role="RP")
            total = float(pp.get("total_pp") or 0)
            if best_pp is None or total > best_pp:
                best_pp = total
        if best_pp is None:
            for prop_row in matched:
                pp = _compute_pp(prop_row, role="RP")
                total = float(pp.get("total_pp") or 0)
                if total > 0 and (best_pp is None or total > best_pp):
                    best_pp = total
        if best_pp is not None and best_pp > 0:
            card["odds_pp_rp"] = round(best_pp, 2)
            attached += 1
    return attached


def fetch_season_saves_holds_by_mlbam(
    conn: Any,
    *,
    season: int,
    mlbam_ids: list[int],
) -> dict[int, dict[str, int]]:
    """Season saves and holds summed from box score pitching lines."""
    if not mlbam_ids:
        return {}
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select mlbam_id, pitching
                from public.player_game_lines
                where season = %s
                  and mlbam_id = any(%s)
                  and pitching is not null
                """,
                (season, mlbam_ids),
            )
            rows = cur.fetchall()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {}
            raise

    out: dict[int, dict[str, int]] = {}
    for mlbam_id, pitching in rows:
        if not pitching or not isinstance(pitching, dict):
            continue
        if not _pitcher_appeared(pitching):
            continue
        mid = int(mlbam_id)
        acc = out.setdefault(mid, {"saves": 0, "holds": 0})
        acc["saves"] += int(pitching.get("saves") or 0)
        acc["holds"] += int(pitching.get("holds") or 0)
    return out


def fetch_game_lines_by_team(
    conn: Any,
    *,
    prop_date: date,
) -> dict[int, dict[str, Any]]:
    """mlb_team_id -> Vegas snapshot for that team's game on ``prop_date``."""
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select
                  home_mlb_team_id,
                  away_mlb_team_id,
                  home_team,
                  away_team,
                  total_line,
                  p_home_win,
                  p_away_win,
                  home_spread,
                  away_spread,
                  books
                from public.odds_api_game_lines
                where prop_date = %s
                """,
                (prop_date,),
            )
            rows = cur.fetchall()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {}
            raise

    cols = [
        "home_mlb_team_id",
        "away_mlb_team_id",
        "home_team",
        "away_team",
        "total_line",
        "p_home_win",
        "p_away_win",
        "home_spread",
        "away_spread",
        "books",
    ]
    by_team: dict[int, dict[str, Any]] = {}
    for row in rows:
        rec = dict(zip(cols, row, strict=True))
        books = rec.get("books") or []
        if isinstance(books, str):
            import json

            books = json.loads(books)
        if rec.get("p_home_win") is None and books:
            p_home, p_away = _consensus_h2h_probs(books)
            rec["p_home_win"] = p_home
            rec["p_away_win"] = p_away

        hid = rec.get("home_mlb_team_id")
        aid = rec.get("away_mlb_team_id")
        if hid is not None:
            by_team[int(hid)] = {
                **rec,
                "is_home": True,
                "team_spread": rec.get("home_spread"),
                "team_p_win": rec.get("p_home_win"),
            }
        if aid is not None:
            by_team[int(aid)] = {
                **rec,
                "is_home": False,
                "team_spread": rec.get("away_spread"),
                "team_p_win": rec.get("p_away_win"),
            }
    return by_team


def attach_rp_pool_context(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
    slate_date: date | None = None,
) -> dict[str, Any]:
    """
    Attach fatigue and Vegas fields for bullpen pool analysis.

    Sets on each card:
      rp_pitched_yesterday, rp_pitched_two_days_ago, rp_back_to_back, rp_fresh
      team_vegas_p_win, team_vegas_spread, team_vegas_spread_abs, team_vegas_total
    """
    day = slate_date or scoring_day_et()
    day_yesterday = day - timedelta(days=1)
    day_2_ago = day - timedelta(days=2)

    rp_cards = [c for c in cards if _is_rp_pool_card(c)]
    pitcher_ids = sorted(
        {int(c["mlbam_id"]) for c in rp_cards if c.get("mlbam_id") is not None}
    )
    saves_holds = fetch_season_saves_holds_by_mlbam(
        conn, season=season, mlbam_ids=pitcher_ids
    )

    for card in rp_cards:
        card.setdefault("rp_pp_season", None)
        card["rp_season_saves"] = None
        card["rp_season_holds"] = None

    pp_summaries = 0
    for card in rp_cards:
        mid = card.get("mlbam_id")
        if mid is None:
            continue
        mid_int = int(mid)
        sh = saves_holds.get(mid_int) or {}
        card["rp_season_saves"] = sh.get("saves", 0)
        card["rp_season_holds"] = sh.get("holds", 0)
        if (card.get("rp_pp_season") or {}).get("qualified_games"):
            pp_summaries += 1

    pitch_dates = fetch_pitch_dates_by_mlbam(
        conn,
        season=season,
        mlbam_ids=pitcher_ids,
        start=day_2_ago,
        end=day_yesterday,
    )
    vegas_by_team = fetch_game_lines_by_team(conn, prop_date=day)

    teams_with_vegas: set[int] = set()
    fresh_count = 0
    b2b_count = 0

    for card in cards:
        if not _is_rp_pool_card(card):
            card.setdefault("rp_pp_season", None)
            card["rp_season_saves"] = None
            card["rp_season_holds"] = None
        card["rp_pitched_yesterday"] = None
        card["rp_pitched_two_days_ago"] = None
        card["rp_back_to_back"] = None
        card["rp_fresh"] = None
        card["team_vegas_p_win"] = None
        card["team_vegas_spread"] = None
        card["team_vegas_spread_abs"] = None
        card["team_vegas_total"] = None
        card["vegas_slate_date"] = day.isoformat()

        mlbam = card.get("mlbam_id")
        tid = card.get("mlb_team_id")

        if mlbam is not None and str(card.get("position_code") or "") == "1":
            dates = pitch_dates.get(int(mlbam), set())
            y_iso = day_yesterday.isoformat()
            d2_iso = day_2_ago.isoformat()
            card["rp_pitched_yesterday"] = y_iso in dates
            card["rp_pitched_two_days_ago"] = d2_iso in dates
            card["rp_back_to_back"] = (
                card["rp_pitched_yesterday"] and card["rp_pitched_two_days_ago"]
            )
            card["rp_fresh"] = not card["rp_back_to_back"]
            if card["rp_back_to_back"]:
                b2b_count += 1
            elif card["rp_fresh"]:
                fresh_count += 1

        if tid is not None:
            v = vegas_by_team.get(int(tid))
            if v:
                p_win = v.get("team_p_win")
                spread = v.get("team_spread")
                if p_win is not None:
                    card["team_vegas_p_win"] = round(float(p_win), 4)
                if spread is not None:
                    sp = float(spread)
                    card["team_vegas_spread"] = round(sp, 1)
                    card["team_vegas_spread_abs"] = round(abs(sp), 1)
                total = v.get("total_line")
                if total is not None:
                    card["team_vegas_total"] = float(total)
                teams_with_vegas.add(int(tid))

    return {
        "slate_date": day.isoformat(),
        "rp_cards": len(rp_cards),
        "pp_season_attached": pp_summaries,
        "pitchers_checked": len(pitcher_ids),
        "fresh_relievers": fresh_count,
        "back_to_back_relievers": b2b_count,
        "teams_with_vegas": len(teams_with_vegas),
        "vegas_games": len(vegas_by_team) // 2 if vegas_by_team else 0,
    }
