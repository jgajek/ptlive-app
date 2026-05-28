"""Join Odds API props to PT Live cards and compute slot projections."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from ptlive.api import roster_builder_db
from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.odds_api.markets import BATTER_REQUIRED_MARKETS, SP_REQUIRED_MARKETS
from ptlive.odds_api.pp_compute import (
    batter_expected_pp,
    pitcher_expected_pp,
    player_props_from_lines,
)
from ptlive.player_names import join_lookup_name
from ptlive.roster.rules import eligible_for_slot
from ptlive.roster.daily_pp import scoring_day_et


def _slot_prop_role(slot: str) -> str:
    if slot in ("SP1", "SP2"):
        return "SP"
    if slot in ("RP1", "RP2"):
        return "RP"
    return "batter"


def _fetch_props_rows(conn: Any, prop_date: date) -> list[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select
              player_name,
              event_id,
              home_team,
              away_team,
              role,
              lines,
              has_required_markets,
              missing_markets
            from public.odds_api_player_props
            where prop_date = %s
            """,
            (prop_date,),
        )
        cols = [d[0] for d in cur.description]
        rows = []
        for raw in cur.fetchall():
            row = dict(zip(cols, raw, strict=True))
            lines = row.get("lines")
            if lines and not isinstance(lines, dict):
                row["lines"] = json.loads(lines)
            miss = row.get("missing_markets")
            if miss and not isinstance(miss, list):
                row["missing_markets"] = json.loads(miss)
            rows.append(row)
    return rows


def _build_props_by_lookup(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    by_key: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        key = join_lookup_name(row["player_name"])
        by_key.setdefault(key, []).append(row)
    return by_key


def _compute_pp(row: dict[str, Any], *, role: str) -> dict[str, Any]:
    pp = player_props_from_lines(
        player=row["player_name"],
        event_id=row["event_id"],
        home_team=row.get("home_team") or "",
        away_team=row.get("away_team") or "",
        lines_json=row.get("lines") or {},
    )
    if role == "batter":
        return batter_expected_pp(pp)
    return pitcher_expected_pp(pp, is_sp=(role == "SP"))


# (pp_key, display label, optional expected-stat key from pp_compute)
_BATTER_PP_COMPONENTS: list[tuple[str, str, str | None]] = [
    ("singles_pp", "Singles (4 PP)", "e_singles"),
    ("doubles_pp", "Doubles (6 PP)", "e_doubles"),
    ("triples_pp", "Triples (10 PP)", "e_triples"),
    ("home_runs_pp", "Home runs (15 PP)", "e_hr"),
    ("hr_bonus_3plus_pp", "3+ HR bonus", None),
    ("hits_bonus_4plus_pp", "4+ hit bonus", None),
    ("runs_pp", "Runs (6 PP)", "e_runs"),
    ("rbi_pp", "RBI (6 PP)", "e_rbi"),
    ("bb_hbp_pp", "BB/HBP (3 PP)", "e_bb"),
    ("sb_pp", "Stolen bases (10 PP)", "e_sb"),
    ("cs_pp", "Caught stealing (-2 PP)", None),
]

_SP_PP_COMPONENTS: list[tuple[str, str, str | None]] = [
    ("innings_pp", "Innings (4/3 PP per out)", "e_outs"),
    ("win_pp", "Win (20 PP)", "e_win"),
    ("strikeouts_pp", "Strikeouts (2 PP)", "e_k"),
    ("k_bonus_10plus_pp", "10+ K bonus", None),
    ("earned_runs_pp", "Earned runs (-2 PP)", "e_er"),
    ("bb_hbp_pp", "Walks/HBP (-1 PP)", "e_bb"),
    ("qs_pp", "Quality start", None),
    ("cg_pp", "Complete game", None),
    ("shutout_pp", "Shutout", None),
]

_RP_PP_COMPONENTS: list[tuple[str, str, str | None]] = [
    ("win_pp", "Win (12 PP)", "e_win"),
    ("strikeouts_pp", "Strikeouts (3 PP)", "e_k"),
    ("earned_runs_pp", "Earned runs (-2 PP)", "e_er"),
    ("bb_hbp_pp", "Walks/HBP (-1 PP)", "e_bb"),
    ("save_pp", "Save", None),
    ("hold_pp", "Hold", None),
    ("blown_save_pp", "Blown save", None),
]


def _pp_breakdown(pp: dict[str, Any], *, role: str) -> list[dict[str, Any]]:
    if role == "batter":
        spec = _BATTER_PP_COMPONENTS
    elif role == "SP":
        spec = _SP_PP_COMPONENTS
    else:
        spec = _RP_PP_COMPONENTS

    lines: list[dict[str, Any]] = []
    for key, label, expected_key in spec:
        raw = pp.get(key)
        if raw is None:
            continue
        points = round(float(raw), 2)
        if points == 0:
            continue
        line: dict[str, Any] = {"key": key, "label": label, "points": points}
        if expected_key:
            exp = pp.get(expected_key)
            if exp is not None:
                line["expected"] = round(float(exp), 3)
        lines.append(line)

    lines.sort(key=lambda row: (-abs(row["points"]), row["label"]))
    return lines


def list_slot_projections(
    cfg: AppConfig,
    *,
    slot: str,
    include_partial: bool = False,
    prop_date: date | None = None,
    season: int | None = None,
) -> dict[str, Any]:
    prop_date = prop_date or scoring_day_et()
    season = season or cfg.mlb_season
    slot_role = _slot_prop_role(slot)

    with pg.connection(cfg) as conn:
        cards = roster_builder_db.fetch_builder_cards(conn, season=season, days=1)
        prop_rows = _fetch_props_rows(conn, prop_date)

    props_by_key = _build_props_by_lookup(prop_rows)
    results: list[dict[str, Any]] = []

    for card in cards:
        name_key = join_lookup_name(card.get("player_name") or "")
        if not name_key:
            continue
        if not eligible_for_slot(
            position_code=str(card.get("position_code") or ""),
            pitcher_subtype=card.get("pitcher_subtype"),
            slot=slot,
            is_two_way=bool(card.get("is_two_way")),
            brefid=card.get("brefid"),
        ):
            continue

        matched = [
            r
            for r in props_by_key.get(name_key, [])
            if (r.get("role") or "") == slot_role
        ]
        if not matched:
            continue

        for prop_row in matched:
            fully_priced = bool(prop_row.get("has_required_markets"))
            if not fully_priced and not include_partial:
                continue

            pp = _compute_pp(prop_row, role=slot_role)
            total_pp = round(float(pp.get("total_pp") or 0), 4)
            if not fully_priced and total_pp <= 0:
                continue

            missing = prop_row.get("missing_markets") or []
            if isinstance(missing, str):
                missing = json.loads(missing)

            results.append(
                {
                    "card_id": card["card_id"],
                    "player_name": card.get("player_name"),
                    "brefid": card.get("brefid"),
                    "tier": card.get("tier"),
                    "card_value": card.get("card_value"),
                    "position_code": card.get("position_code"),
                    "position_label": card.get("position_label"),
                    "pitcher_subtype": card.get("pitcher_subtype"),
                    "franchise": card.get("franchise"),
                    "mlb_team_abbr": card.get("mlb_team_abbr"),
                    "odds_player_name": prop_row["player_name"],
                    "event_id": prop_row["event_id"],
                    "home_team": prop_row.get("home_team"),
                    "away_team": prop_row.get("away_team"),
                    "has_required_markets": fully_priced,
                    "missing_markets": missing,
                    "projection_basis": pp.get("projection_basis"),
                    "proj_pp_slot": total_pp,
                    "total_pp": total_pp,
                    "pp_breakdown": _pp_breakdown(pp, role=slot_role),
                }
            )

    results.sort(key=lambda r: (-r["proj_pp_slot"], -(r.get("card_value") or 0)))

    return {
        "slot": slot,
        "prop_date": prop_date.isoformat(),
        "season": season,
        "include_partial": include_partial,
        "rows": results,
        "count": len(results),
    }
