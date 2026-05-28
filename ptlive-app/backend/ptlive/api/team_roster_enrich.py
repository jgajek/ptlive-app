"""PT card + PP totals for MLB team roster rows."""

from __future__ import annotations

from typing import Any

from ptlive.roster.roster_pp_period import attach_team_roster_pp_totals
from ptlive.roster.roster_savant import fetch_savant_by_mlbam


def fetch_pt_cards_by_mlbam(
    conn: Any, *, season: int, mlbam_ids: list[int]
) -> dict[int, dict[str, Any]]:
    if not mlbam_ids:
        return {}
    with conn.cursor() as cur:
        cur.execute(
            """
            select
              c.card_id,
              c.tier,
              c.card_value,
              c.is_two_way,
              c.position_label,
              c.pitcher_subtype,
              x.mlbam_id
            from public.pt_cards c
            join public.player_id_crosswalk x on x.brefid = c.brefid
            where c.season = %s
              and x.mlbam_id = any(%s)
            """,
            (season, mlbam_ids),
        )
        out: dict[int, dict[str, Any]] = {}
        for (
            card_id,
            tier,
            card_value,
            is_two_way,
            position_label,
            pitcher_subtype,
            mlbam_id,
        ) in cur.fetchall():
            out[int(mlbam_id)] = {
                "card_id": int(card_id),
                "tier": tier,
                "card_value": float(card_value) if card_value is not None else None,
                "is_two_way": bool(is_two_way),
                "position_label": position_label,
                "pitcher_subtype": pitcher_subtype,
            }
        return out


def enrich_team_roster(
    conn: Any,
    roster: list[dict[str, Any]],
    *,
    season: int,
    mlb_team_id: int,
) -> list[dict[str, Any]]:
    if not roster:
        return roster

    mlbam_ids = [int(r["mlbam_id"]) for r in roster]
    attach_team_roster_pp_totals(
        conn, roster, season=season, mlb_team_id=mlb_team_id
    )
    cards_by_mlbam = fetch_pt_cards_by_mlbam(conn, season=season, mlbam_ids=mlbam_ids)
    batter_savant = fetch_savant_by_mlbam(
        conn, season=season, role="batter", mlbam_ids=mlbam_ids
    )
    pitcher_savant = fetch_savant_by_mlbam(
        conn, season=season, role="pitcher", mlbam_ids=mlbam_ids
    )

    enriched: list[dict[str, Any]] = []
    for row in roster:
        mid = int(row["mlbam_id"])
        card = cards_by_mlbam.get(mid)
        enriched.append(
            {
                **row,
                "card_id": card.get("card_id") if card else None,
                "tier": card.get("tier") if card else None,
                "card_value": card.get("card_value") if card else None,
                "is_two_way": bool(card.get("is_two_way")) if card else False,
                "position_label": card.get("position_label") if card else None,
                "pitcher_subtype": card.get("pitcher_subtype") if card else None,
                "savant_batter": batter_savant.get(mid),
                "savant_pitcher": pitcher_savant.get(mid),
            }
        )
    return enriched
