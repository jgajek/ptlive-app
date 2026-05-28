"""Roster summary totals (season MED PP / PP/G and projection E[PP] by source)."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from ptlive.api.player_pp_history import attach_builder_season_pp_summaries
from ptlive.roster.batter_pool_enrich import attach_odds_batter_pp
from ptlive.roster.rules import ALL_SLOTS, pp_for_slot
from ptlive.roster.rp_pool_enrich import attach_odds_rp_pp, _is_rp_pool_card
from ptlive.roster.rotowire_attach import attach_rotowire_pp
from ptlive.roster.sp_pool_enrich import attach_odds_sp_pp
from ptlive.roster.thebatx_attach import attach_thebatx_batter_pp, attach_thebatx_sp_pp

ProjectionSource = Literal["batx", "rotowire", "odds"]


def _season_summary_for_slot(card: dict[str, Any], slot: str) -> dict[str, Any] | None:
    if slot in ("SP1", "SP2"):
        return card.get("sp_pp_season")
    if slot in ("RP1", "RP2"):
        return card.get("rp_pp_season")
    return card.get("batter_pp_season")


def _projection_components(
    card: dict[str, Any], *, source: ProjectionSource
) -> tuple[float, float, float]:
    if source == "batx":
        return (
            float(card.get("thebatx_pp") or 0),
            float(card.get("thebatx_sp_pp") or 0),
            0.0,
        )
    if source == "rotowire":
        return (
            float(card.get("rotowire_pp_bat") or 0),
            float(card.get("rotowire_pp_sp") or 0),
            float(card.get("rotowire_pp_rp") or 0),
        )
    return (
        float(card.get("odds_pp_bat") or 0),
        float(card.get("odds_pp_sp") or 0),
        float(card.get("odds_pp_rp") or 0),
    )


def projected_pp_for_slot(
    card: dict[str, Any], slot: str, *, source: ProjectionSource
) -> float:
    pp_bat, pp_sp, pp_rp = _projection_components(card, source=source)
    return pp_for_slot(slot=slot, pp_bat=pp_bat, pp_sp=pp_sp, pp_rp=pp_rp)


def attach_season_pp_summaries(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
) -> None:
    """Attach batter / SP / RP season summaries used for MED PP and PP/G totals."""
    attach_builder_season_pp_summaries(conn, cards, season=season)


def enrich_cards_for_roster_metrics(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
    slate_date: date,
) -> None:
    attach_season_pp_summaries(conn, cards, season=season)
    attach_thebatx_batter_pp(conn, cards, season=season, slate_date=slate_date)
    attach_thebatx_sp_pp(conn, cards, season=season, slate_date=slate_date)
    attach_rotowire_pp(conn, cards, season=season, slate_date=slate_date)
    attach_odds_batter_pp(conn, cards, prop_date=slate_date)
    attach_odds_sp_pp(conn, cards, prop_date=slate_date)
    attach_odds_rp_pp(conn, cards, prop_date=slate_date)


def compute_roster_summary_metrics(
    assignments: dict[str, int],
    cards_by_id: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    med_sum = 0.0
    med_count = 0
    ppg_sum = 0.0
    ppg_count = 0
    batx_total = 0.0
    rotowire_total = 0.0
    odds_total = 0.0
    filled = 0

    for slot in ALL_SLOTS:
        cid = assignments.get(slot)
        if cid is None:
            continue
        card = cards_by_id.get(int(cid))
        if card is None:
            continue
        filled += 1
        summary = _season_summary_for_slot(card, slot)
        if summary:
            med = summary.get("median_pp")
            if med is not None:
                med_sum += float(med)
                med_count += 1
            ppg = summary.get("pp_per_game")
            if ppg is not None:
                ppg_sum += float(ppg)
                ppg_count += 1
        batx_total += projected_pp_for_slot(card, slot, source="batx")
        rotowire_total += projected_pp_for_slot(card, slot, source="rotowire")
        odds_total += projected_pp_for_slot(card, slot, source="odds")

    return {
        "filled_slots": filled,
        "med_pp_sum": round(med_sum, 1) if med_count else None,
        "pp_per_game_sum": round(ppg_sum, 1) if ppg_count else None,
        "batx_pp_total": round(batx_total, 1),
        "rotowire_pp_total": round(rotowire_total, 1),
        "odds_pp_total": round(odds_total, 1),
    }
