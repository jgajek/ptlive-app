"""Attach RotoWire projected PP from DB to roster builder cards."""

from __future__ import annotations

from datetime import date
from typing import Any


def fetch_rotowire_by_card_id(
    conn: Any,
    *,
    season: int,
    slate_date: date,
    card_ids: list[int],
) -> dict[int, dict[str, Any]]:
    if not card_ids:
        return {}
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select
                  p.card_id,
                  p.player_name,
                  p.pp_bat,
                  p.pp_sp,
                  p.pp_rp,
                  p.has_batting,
                  p.has_pitching,
                  p.pitcher_role_used,
                  p.rw_team,
                  p.rw_opp,
                  i.slate_date,
                  i.imported_at
                from public.rotowire_active_projections p
                join public.rotowire_active_imports i on i.id = p.import_id
                where i.season = %s
                  and i.slate_date = %s
                  and p.card_id = any(%s)
                """,
                (season, slate_date, card_ids),
            )
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {}
            raise

    out: dict[int, dict[str, Any]] = {}
    for row in rows:
        cid = row.get("card_id")
        if cid is None:
            continue
        out[int(cid)] = row
    return out


def attach_rotowire_pp(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
    slate_date: date,
) -> dict[str, Any]:
    """Set ``rotowire_pp_bat`` / ``rotowire_pp_sp`` / ``rotowire_pp_rp`` on matched cards."""
    card_ids = [int(c["card_id"]) for c in cards if c.get("card_id") is not None]
    by_id = fetch_rotowire_by_card_id(
        conn, season=season, slate_date=slate_date, card_ids=card_ids
    )
    mapped = 0
    for card in cards:
        cid = card.get("card_id")
        proj = by_id.get(int(cid)) if cid is not None else None
        if not proj:
            card["rotowire_pp_bat"] = None
            card["rotowire_pp_sp"] = None
            card["rotowire_pp_rp"] = None
            card["rotowire_slate_date"] = None
            continue
        mapped += 1
        card["rotowire_pp_bat"] = float(proj.get("pp_bat") or 0)
        card["rotowire_pp_sp"] = float(proj.get("pp_sp") or 0)
        card["rotowire_pp_rp"] = float(proj.get("pp_rp") or 0)
        card["rotowire_team"] = proj.get("rw_team")
        card["rotowire_opp"] = proj.get("rw_opp")
        card["rotowire_slate_date"] = (
            proj["slate_date"].isoformat()
            if hasattr(proj.get("slate_date"), "isoformat")
            else proj.get("slate_date")
        )

    return {
        "slate_date": slate_date.isoformat(),
        "cards_with_projection": mapped,
        "pool_size": len(by_id),
    }
