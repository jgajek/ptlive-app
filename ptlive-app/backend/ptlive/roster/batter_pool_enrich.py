"""Batter pool context for roster builder (season PP, Odds API props)."""

from __future__ import annotations

from datetime import date
from typing import Any

from ptlive.api.projections_service import (
    _build_props_by_lookup,
    _compute_pp,
    _fetch_props_rows,
)
from ptlive.player_names import join_lookup_name


def _is_batter_pool_card(card: dict[str, Any]) -> bool:
    pos = str(card.get("position_code") or "").strip()
    if pos != "1":
        return True
    return bool(card.get("is_two_way"))


def attach_odds_batter_pp(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    prop_date: date,
) -> int:
    """Set ``odds_pp_bat`` on batter / two-way cards with Odds API hitter props."""
    rows = _fetch_props_rows(conn, prop_date)
    props_by_key = _build_props_by_lookup(rows)
    attached = 0
    for card in cards:
        card["odds_pp_bat"] = None
        if not _is_batter_pool_card(card):
            continue
        key = join_lookup_name(card.get("player_name") or "")
        if not key:
            continue
        matched = [r for r in props_by_key.get(key, []) if (r.get("role") or "") == "batter"]
        if not matched:
            continue
        best_pp: float | None = None
        for prop_row in matched:
            if not prop_row.get("has_required_markets"):
                continue
            pp = _compute_pp(prop_row, role="batter")
            total = float(pp.get("total_pp") or 0)
            if best_pp is None or total > best_pp:
                best_pp = total
        if best_pp is None:
            for prop_row in matched:
                pp = _compute_pp(prop_row, role="batter")
                total = float(pp.get("total_pp") or 0)
                if total > 0 and (best_pp is None or total > best_pp):
                    best_pp = total
        if best_pp is not None and best_pp > 0:
            card["odds_pp_bat"] = round(best_pp, 2)
            attached += 1
    return attached


def attach_batter_pool_context(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
    slate_date: date | None = None,
) -> dict[str, Any]:
    """Enrich batter / two-way cards with season PP summary and Odds API E[PP]."""
    from ptlive.roster.daily_pp import scoring_day_et

    day = slate_date or scoring_day_et()
    batter_cards = [c for c in cards if _is_batter_pool_card(c)]

    pp_summaries = sum(
        1
        for card in batter_cards
        if (card.get("batter_pp_season") or {}).get("qualified_games")
    )

    odds_attached = attach_odds_batter_pp(conn, cards, prop_date=day)

    for card in cards:
        if not _is_batter_pool_card(card):
            card.setdefault("batter_pp_season", None)
            if "odds_pp_bat" not in card:
                card["odds_pp_bat"] = None

    return {
        "slate_date": day.isoformat(),
        "batter_cards": len(batter_cards),
        "pp_season_attached": pp_summaries,
        "odds_attached": odds_attached,
    }
