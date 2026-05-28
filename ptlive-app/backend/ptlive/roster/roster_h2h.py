"""Attach precomputed H2H matchup stats to roster builder hitter cards (vs Opp SP)."""

from __future__ import annotations

from typing import Any

from ptlive.api.h2h_db import fetch_h2h_matchups_bulk


def _is_hitter_card(card: dict[str, Any]) -> bool:
    pos = str(card.get("position_code") or "").strip()
    return not (pos == "1" and not bool(card.get("is_two_way")))


def attach_builder_h2h_matchups(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
) -> dict[str, Any]:
    """
    Set ``opp_sp_h2h_matchup`` on hitter cards that have an opposing probable SP.

    Uses the same Log5 + Savant-qualified-pool effective percentiles as the H2H page.
    """
    pairs: list[tuple[int, int]] = []
    for card in cards:
        card["opp_sp_h2h_matchup"] = None
        if not _is_hitter_card(card):
            continue
        hid = card.get("mlbam_id")
        pid = card.get("opp_probable_sp_mlbam_id")
        if hid is None or pid is None:
            continue
        pairs.append((int(hid), int(pid)))

    lookup = fetch_h2h_matchups_bulk(conn, season=season, pairs=pairs)
    matched = 0
    for card in cards:
        if not _is_hitter_card(card):
            continue
        hid = card.get("mlbam_id")
        pid = card.get("opp_probable_sp_mlbam_id")
        if hid is None or pid is None:
            continue
        row = lookup.get((int(hid), int(pid)))
        if row:
            card["opp_sp_h2h_matchup"] = row
            matched += 1

    return {
        "pairs_requested": len(pairs),
        "pairs_matched": matched,
    }
