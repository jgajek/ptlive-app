"""Roster builder optimal lineup (BATX, RotoWire, or Odds API projections + PuLP)."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.roster.builder_slate import resolve_builder_slate
from ptlive.roster.ilp_solver import RP_SLOTS, OptimizerEntry, roster_projected_total, solve_ilp_roster
from ptlive.roster.rules import ALL_SLOTS
from ptlive.roster.batter_pool_enrich import attach_odds_batter_pp
from ptlive.roster.rotowire_attach import fetch_rotowire_by_card_id
from ptlive.roster.rp_pool_enrich import attach_odds_rp_pp
from ptlive.roster.sp_pool_enrich import attach_odds_sp_pp
from ptlive.roster.thebatx_attach import attach_thebatx_batter_pp, attach_thebatx_sp_pp
from ptlive.api.roster_builder_db import fetch_builder_cards

ProjectionSource = Literal["batx", "rotowire", "odds"]
RP_MAX_RATING_DEFAULT = 79


def _card_pid(card: dict[str, Any]) -> str:
    bref = (card.get("brefid") or "").strip()
    if bref:
        return bref
    return f"card:{card.get('card_id')}"


def _pool_card_filter(card: dict[str, Any]) -> bool:
    if card.get("is_on_injured_list"):
        return False
    return True


def _entries_from_batx(cards: list[dict[str, Any]]) -> tuple[list[OptimizerEntry], dict[str, Any]]:
    entries: list[OptimizerEntry] = []
    skipped_no_proj = 0
    for card in cards:
        if not _pool_card_filter(card):
            continue
        pos = str(card.get("position_code") or "").strip()
        is_tw = bool(card.get("is_two_way"))
        pp_bat = float(card.get("thebatx_pp") or 0)
        pp_sp = float(card.get("thebatx_sp_pp") or 0)
        pp_rp = 0.0
        if pos == "1" and not is_tw:
            if pp_sp <= 0:
                skipped_no_proj += 1
                continue
        elif is_tw:
            if pp_bat <= 0 and pp_sp <= 0:
                skipped_no_proj += 1
                continue
        else:
            if pp_bat <= 0:
                skipped_no_proj += 1
                continue
        entries.append(
            OptimizerEntry(
                card_id=int(card["card_id"]),
                pid=_card_pid(card),
                player_name=str(card.get("player_name") or ""),
                rating=int(card.get("card_value") or 0),
                position_code=pos,
                pitcher_subtype=card.get("pitcher_subtype"),
                is_two_way=is_tw,
                brefid=card.get("brefid"),
                pp_bat=pp_bat,
                pp_sp=pp_sp,
                pp_rp=pp_rp,
            )
        )
    meta = {
        "pool_size": len(entries),
        "skipped_no_projection": skipped_no_proj,
        "skipped_injured": sum(1 for c in cards if c.get("is_on_injured_list")),
    }
    return entries, meta


def _active_rotowire_import(
    conn: Any, *, season: int, slate_date: date
) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select id, slate_date, rows_imported, rows_matched, imported_at
                from public.rotowire_active_imports
                where season = %s and slate_date = %s
                """,
                (season, slate_date),
            )
            row = cur.fetchone()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return None
            raise
        if not row:
            return None
        cols = [d[0] for d in cur.description]
        out = dict(zip(cols, row, strict=True))
        if out.get("id") is not None:
            out["id"] = str(out["id"])
        if out.get("slate_date") is not None and hasattr(out["slate_date"], "isoformat"):
            out["slate_date"] = out["slate_date"].isoformat()
        if out.get("imported_at") is not None and hasattr(out["imported_at"], "isoformat"):
            out["imported_at"] = out["imported_at"].isoformat()
        return out


def _entries_from_rotowire(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
    slate_date: date,
) -> tuple[list[OptimizerEntry], dict[str, Any]]:
    active = _active_rotowire_import(conn, season=season, slate_date=slate_date)
    if active is None:
        raise FileNotFoundError(
            f"No RotoWire import for slate {slate_date.isoformat()}. "
            "Upload the daily CSV on the Sync page."
        )

    card_ids = [int(c["card_id"]) for c in cards if c.get("card_id") is not None]
    by_id = fetch_rotowire_by_card_id(
        conn, season=season, slate_date=slate_date, card_ids=card_ids
    )

    entries: list[OptimizerEntry] = []
    skipped_no_proj = 0
    skipped_filtered = 0
    for card in cards:
        if not _pool_card_filter(card):
            skipped_filtered += 1
            continue
        cid = card.get("card_id")
        proj = by_id.get(int(cid)) if cid is not None else None
        if proj is None:
            skipped_no_proj += 1
            continue
        pp_bat = float(proj.get("pp_bat") or 0)
        pp_sp = float(proj.get("pp_sp") or 0)
        pp_rp = float(proj.get("pp_rp") or 0)
        if pp_bat <= 0 and pp_sp <= 0 and pp_rp <= 0:
            skipped_no_proj += 1
            continue
        pos = str(card.get("position_code") or "").strip()
        entries.append(
            OptimizerEntry(
                card_id=int(card["card_id"]),
                pid=_card_pid(card),
                player_name=str(card.get("player_name") or proj.get("player_name") or ""),
                rating=int(card.get("card_value") or 0),
                position_code=pos,
                pitcher_subtype=card.get("pitcher_subtype"),
                is_two_way=bool(card.get("is_two_way")),
                brefid=card.get("brefid"),
                pp_bat=pp_bat,
                pp_sp=pp_sp,
                pp_rp=pp_rp,
            )
        )

    meta = {
        "pool_size": len(entries),
        "import_id": active.get("id"),
        "rows_imported": active.get("rows_imported"),
        "rows_matched": active.get("rows_matched"),
        "skipped_no_projection": skipped_no_proj,
        "skipped_injured_or_filtered": skipped_filtered,
    }
    return entries, meta


def _attach_odds_projections(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    prop_date: date,
) -> dict[str, int]:
    return {
        "batter": attach_odds_batter_pp(conn, cards, prop_date=prop_date),
        "sp": attach_odds_sp_pp(conn, cards, prop_date=prop_date),
        "rp": attach_odds_rp_pp(conn, cards, prop_date=prop_date),
    }


def _entries_from_odds(cards: list[dict[str, Any]]) -> tuple[list[OptimizerEntry], dict[str, Any]]:
    entries: list[OptimizerEntry] = []
    skipped_no_proj = 0
    for card in cards:
        if not _pool_card_filter(card):
            continue
        pp_bat = float(card.get("odds_pp_bat") or 0)
        pp_sp = float(card.get("odds_pp_sp") or 0)
        pp_rp = float(card.get("odds_pp_rp") or 0)
        if pp_bat <= 0 and pp_sp <= 0 and pp_rp <= 0:
            skipped_no_proj += 1
            continue
        pos = str(card.get("position_code") or "").strip()
        entries.append(
            OptimizerEntry(
                card_id=int(card["card_id"]),
                pid=_card_pid(card),
                player_name=str(card.get("player_name") or ""),
                rating=int(card.get("card_value") or 0),
                position_code=pos,
                pitcher_subtype=card.get("pitcher_subtype"),
                is_two_way=bool(card.get("is_two_way")),
                brefid=card.get("brefid"),
                pp_bat=pp_bat,
                pp_sp=pp_sp,
                pp_rp=pp_rp,
            )
        )
    meta = {
        "pool_size": len(entries),
        "skipped_no_projection": skipped_no_proj,
        "skipped_injured": sum(1 for c in cards if c.get("is_on_injured_list")),
    }
    return entries, meta


def _builder_slate_date(cfg: AppConfig) -> date:
    slate = resolve_builder_slate(cfg)
    return date.fromisoformat(str(slate["slate_date"]))


def optimizer_status(cfg: AppConfig) -> dict[str, Any]:
    season = cfg.mlb_season
    slate_day = _builder_slate_date(cfg)
    with pg.connection(cfg) as conn:
        cards = fetch_builder_cards(conn, season=season, days=1)
        attach_thebatx_batter_pp(conn, cards, season=season, slate_date=slate_day)
        attach_thebatx_sp_pp(conn, cards, season=season, slate_date=slate_day)
        _attach_odds_projections(conn, cards, prop_date=slate_day)
        rw_active = _active_rotowire_import(conn, season=season, slate_date=slate_day)

    batx_hitters = sum(1 for c in cards if (c.get("thebatx_pp") or 0) > 0)
    batx_sp = sum(1 for c in cards if (c.get("thebatx_sp_pp") or 0) > 0)
    odds_hitters = sum(1 for c in cards if (c.get("odds_pp_bat") or 0) > 0)
    odds_sp = sum(1 for c in cards if (c.get("odds_pp_sp") or 0) > 0)
    odds_rp = sum(1 for c in cards if (c.get("odds_pp_rp") or 0) > 0)
    rw_matched = int(rw_active.get("rows_matched") or 0) if rw_active else 0

    return {
        "season": season,
        "builder_slate_date": slate_day.isoformat(),
        "tier_caps": {"perfect": 2, "diamond": 3, "gold": 4},
        "rp_max_rating_default": RP_MAX_RATING_DEFAULT,
        "batx": {
            "available": batx_hitters > 0 or batx_sp > 0,
            "mapped_hitters": batx_hitters,
            "mapped_sp": batx_sp,
            "slate_date": cards[0].get("thebatx_slate_date") if cards else None,
        },
        "rotowire": {
            "available": rw_active is not None and rw_matched > 0,
            "slate_date": rw_active.get("slate_date") if rw_active else None,
            "rows_imported": rw_active.get("rows_imported") if rw_active else None,
            "rows_matched": rw_matched if rw_active else None,
            "imported_at": rw_active.get("imported_at") if rw_active else None,
        },
        "odds": {
            "available": odds_hitters > 0 or odds_sp > 0 or odds_rp > 0,
            "mapped_hitters": odds_hitters,
            "mapped_sp": odds_sp,
            "mapped_rp": odds_rp,
            "prop_date": slate_day.isoformat(),
        },
    }


def run_roster_optimize(
    cfg: AppConfig,
    *,
    projection_source: ProjectionSource,
    rp_max_rating: int | None = RP_MAX_RATING_DEFAULT,
) -> dict[str, Any]:
    season = cfg.mlb_season
    slate_day = _builder_slate_date(cfg)
    with pg.connection(cfg) as conn:
        cards = fetch_builder_cards(conn, season=season, days=1)
        if projection_source == "batx":
            batx_meta = attach_thebatx_batter_pp(
                conn, cards, season=season, slate_date=slate_day
            )
            sp_meta = attach_thebatx_sp_pp(
                conn, cards, season=season, slate_date=slate_day
            )
            entries, pool_meta = _entries_from_batx(cards)
            source_meta = {"batx_hitter": batx_meta, "batx_sp": sp_meta}
        elif projection_source == "rotowire":
            entries, pool_meta = _entries_from_rotowire(
                conn, cards, season=season, slate_date=slate_day
            )
            source_meta = {}
        else:
            odds_meta = _attach_odds_projections(conn, cards, prop_date=slate_day)
            entries, pool_meta = _entries_from_odds(cards)
            source_meta = {"odds": odds_meta}

    allow_empty_rp = projection_source == "odds"
    min_slots = len(ALL_SLOTS) - (len(RP_SLOTS) if allow_empty_rp else 0)
    if len(entries) < min_slots:
        raise RuntimeError(
            f"Too few players with {projection_source.upper()} projections "
            f"({len(entries)} eligible); need at least {min_slots}."
        )

    roster = solve_ilp_roster(
        entries,
        rp_max_rating=rp_max_rating,
        allow_empty_rp_slots=allow_empty_rp,
    )
    total_pp = roster_projected_total(roster)

    assignments: dict[str, int] = {}
    slots_out: list[dict[str, Any]] = []
    for slot in ALL_SLOTS:
        ent = roster.get(slot)
        if ent is None:
            continue
        assignments[slot] = ent.card_id
        slots_out.append(
            {
                "slot": slot,
                "card_id": ent.card_id,
                "player_name": ent.player_name,
                "tier": _tier_from_rating(ent.rating),
                "rating": ent.rating,
                "proj_pp": round(ent.pp(slot), 2),
            }
        )

    return {
        "projection_source": projection_source,
        "slate_date": slate_day.isoformat(),
        "rp_max_rating": rp_max_rating,
        "allow_empty_rp_slots": allow_empty_rp,
        "total_projected_pp": total_pp,
        "assignments": assignments,
        "slots": slots_out,
        "pool": pool_meta,
        "source": source_meta,
    }


def _tier_from_rating(rating: int) -> str:
    if rating >= 100:
        return "perfect"
    if rating >= 90:
        return "diamond"
    if rating >= 80:
        return "gold"
    if rating >= 70:
        return "silver"
    if rating >= 60:
        return "bronze"
    return "iron"
