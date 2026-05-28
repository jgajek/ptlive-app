"""Daily PP leaderboards and my-roster rankings."""

from __future__ import annotations

from datetime import date
from typing import Any

from ptlive.api import roster_builder_db
from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.roster.daily_pp import (
    achievement_badges_from_breakdown,
    build_daily_pp_rows,
    card_overall_breakdown_today,
    card_pp_overall_today,
    overall_leaderboard_position_label,
    card_pp_today,
    competition_rank,
    scoring_mode_for_slot,
    scoring_day_et,
)
from ptlive.roster.rules import ALL_SLOTS, eligible_for_slot

SLOT_LEADERBOARD_ORDER: tuple[str, ...] = (
    "C",
    "1B",
    "2B",
    "3B",
    "SS",
    "LF",
    "CF",
    "RF",
    "DH",
    "SP",
    "RP",
)

UTIL_ELIGIBILITY_SLOTS: tuple[str, ...] = ("DH", "UTIL1", "UTIL2")
SP_ELIGIBILITY_SLOTS: tuple[str, ...] = ("SP1", "SP2")
RP_ELIGIBILITY_SLOTS: tuple[str, ...] = ("RP1", "RP2")


def is_ranking_pool_card(card: dict[str, Any]) -> bool:
    """
    Cards counted for my-roster rank denominators: MLB crosswalk, active roster,
    and the player's MLB team is on today's schedule.
    """
    if card.get("mlbam_id") is None:
        return False
    if not card.get("is_on_active_roster"):
        return False
    if card.get("is_on_injured_list"):
        return False
    return bool(card.get("has_game_today"))


def _ranking_pool_cards(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [c for c in cards if is_ranking_pool_card(c)]


def _slot_daily_pp_rows(
    cache: dict[tuple[str, str], list[dict[str, Any]]],
    *,
    pool_key: str,
    cards: list[dict[str, Any]],
    slot: str,
    game_date: date,
    lines_by_mlbam: dict[int, list[tuple[Any, Any, Any]]],
) -> list[dict[str, Any]]:
    key = (pool_key, slot)
    if key not in cache:
        cache[key] = build_daily_pp_rows(
            cards,
            slot=slot,
            game_date=game_date,
            lines_by_mlbam=lines_by_mlbam,
        )
    return cache[key]


def _pp_int(value: float) -> int:
    """PT Live awards whole points only; leaderboards display rounded totals."""
    return int(round(value))


def _entry_from_card(
    card: dict[str, Any],
    *,
    pp_today: int,
    rank: int | None = None,
    position_label: str | None = None,
) -> dict[str, Any]:
    label = position_label if position_label is not None else card.get("position_label")
    return {
        "card_id": card["card_id"],
        "player_name": card.get("player_name"),
        "mlb_team_id": card.get("mlb_team_id"),
        "mlb_team_abbr": card.get("mlb_team_abbr"),
        "tier": card.get("tier"),
        "position_label": label,
        "franchise": card.get("franchise"),
        "pp_today": pp_today,
        "rank": rank,
    }


def _top_n(rows: list[dict[str, Any]], n: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i, row in enumerate(rows[:n]):
        item = dict(row)
        item["rank"] = i + 1
        out.append(item)
    return out


def _eligible_for_any_slot(card: dict[str, Any], slots: tuple[str, ...]) -> bool:
    return any(
        eligible_for_slot(
            position_code=str(card.get("position_code") or ""),
            pitcher_subtype=card.get("pitcher_subtype"),
            slot=slot,
            is_two_way=bool(card.get("is_two_way")),
            brefid=card.get("brefid"),
        )
        for slot in slots
    )


def _dh_leaderboard_rows(
    cards: list[dict[str, Any]],
    lines_by_mlbam: dict[int, list[tuple[Any, Any, Any]]],
) -> list[dict[str, Any]]:
    seen: set[int] = set()
    rows: list[dict[str, Any]] = []
    for card in cards:
        cid = int(card["card_id"])
        if cid in seen:
            continue
        if not _eligible_for_any_slot(card, UTIL_ELIGIBILITY_SLOTS):
            continue
        seen.add(cid)
        pp = _pp_int(card_pp_today(card, lines_by_mlbam, mode="batter"))
        if pp <= 0:
            continue
        rows.append(_entry_from_card(card, pp_today=pp))
    rows.sort(key=lambda r: (-r["pp_today"], r.get("player_name") or ""))
    return rows


def _sp_leaderboard_rows(
    cards: list[dict[str, Any]],
    lines_by_mlbam: dict[int, list[tuple[Any, Any, Any]]],
) -> list[dict[str, Any]]:
    seen: set[int] = set()
    rows: list[dict[str, Any]] = []
    for card in cards:
        cid = int(card["card_id"])
        if cid in seen:
            continue
        if not _eligible_for_any_slot(card, SP_ELIGIBILITY_SLOTS):
            continue
        seen.add(cid)
        pp = _pp_int(card_pp_today(card, lines_by_mlbam, mode="sp"))
        if pp <= 0:
            continue
        rows.append(_entry_from_card(card, pp_today=pp))
    rows.sort(key=lambda r: (-r["pp_today"], r.get("player_name") or ""))
    return rows


def _rp_leaderboard_rows(
    cards: list[dict[str, Any]],
    lines_by_mlbam: dict[int, list[tuple[Any, Any, Any]]],
) -> list[dict[str, Any]]:
    seen: set[int] = set()
    rows: list[dict[str, Any]] = []
    for card in cards:
        cid = int(card["card_id"])
        if cid in seen:
            continue
        if not _eligible_for_any_slot(card, RP_ELIGIBILITY_SLOTS):
            continue
        seen.add(cid)
        pp = _pp_int(card_pp_today(card, lines_by_mlbam, mode="rp_combined"))
        if pp <= 0:
            continue
        rows.append(_entry_from_card(card, pp_today=pp))
    rows.sort(key=lambda r: (-r["pp_today"], r.get("player_name") or ""))
    return rows


def load_leaderboard(
    cfg: AppConfig,
    *,
    assignments: dict[str, int] | None = None,
    game_date: date | None = None,
    use_saved_roster: bool = True,
) -> dict[str, Any]:
    from ptlive.db.saved_rosters import fetch_saved_roster, fetch_saved_roster_meta
    from ptlive.roster.builder_slate import resolve_both_slates

    season = cfg.mlb_season
    _builder, scoring_slate, schedules = resolve_both_slates(cfg)
    active_slate = date.fromisoformat(scoring_slate["slate_date"])
    day = game_date or active_slate

    assign: dict[str, int] = {}
    saved_meta: dict[str, Any] | None = None
    if assignments is not None:
        assign = assignments
    elif use_saved_roster:
        with pg.connection(cfg) as conn:
            saved = fetch_saved_roster(conn, season=season, slate_date=active_slate)
            saved_meta = fetch_saved_roster_meta(
                conn, season=season, slate_date=active_slate
            )
        assign = saved or {}

    with pg.connection(cfg) as conn:
        cards = roster_builder_db.fetch_builder_cards(
            conn, season=season, days=1, through_date=day
        )
        from ptlive.roster.probable_matchups import attach_hitter_probable_matchups

        attach_hitter_probable_matchups(
            cards,
            cfg=cfg,
            conn=conn,
            season=season,
            game_date=day,
            games=schedules.get(day.isoformat()),
        )
        lines_by_mlbam = roster_builder_db.fetch_daily_game_lines(
            conn, season=season, game_date=day
        )

    cards_by_id = {int(c["card_id"]): c for c in cards}
    ranking_pool = _ranking_pool_cards(cards)
    slot_rows_cache: dict[tuple[str, str], list[dict[str, Any]]] = {}

    # My roster
    my_roster: list[dict[str, Any]] = []
    for slot in ALL_SLOTS:
        card_id = assign.get(slot)
        if card_id is None:
            continue
        card = cards_by_id.get(int(card_id))
        if not card:
            continue
        mode = scoring_mode_for_slot(slot)
        pp = _pp_int(card_pp_today(card, lines_by_mlbam, mode=mode))
        slot_rows = _slot_daily_pp_rows(
            slot_rows_cache,
            pool_key="ranking",
            cards=ranking_pool,
            slot=slot,
            game_date=day,
            lines_by_mlbam=lines_by_mlbam,
        )
        eligible_pps = [_pp_int(float(r["pp_total"])) for r in slot_rows]
        rank = competition_rank(float(pp), [float(x) for x in eligible_pps]) if eligible_pps else None
        my_roster.append(
            {
                "slot": slot,
                "card_id": card["card_id"],
                "player_name": card.get("player_name"),
                "mlb_team_id": card.get("mlb_team_id"),
                "mlb_team_abbr": card.get("mlb_team_abbr"),
                "tier": card.get("tier"),
                "pp_today": pp,
                "rank": rank,
                "eligible_count": len(slot_rows),
            }
        )

    # Top 15 overall
    overall_rows: list[dict[str, Any]] = []
    for card in cards:
        pp = _pp_int(card_pp_overall_today(card, lines_by_mlbam))
        if pp <= 0:
            continue
        display_pos = overall_leaderboard_position_label(card, lines_by_mlbam)
        breakdown = card_overall_breakdown_today(card, lines_by_mlbam)
        entry = _entry_from_card(card, pp_today=pp, position_label=display_pos)
        entry["achievement_badges"] = achievement_badges_from_breakdown(breakdown)
        overall_rows.append(entry)
    overall_rows.sort(key=lambda r: (-r["pp_today"], r.get("player_name") or ""))
    top_overall = _top_n(overall_rows, 15)

    # Top 10 per roster slot (DH = DH + UTIL1 + UTIL2 eligibility pool)
    top_by_slot: dict[str, list[dict[str, Any]]] = {}
    for slot in SLOT_LEADERBOARD_ORDER:
        if slot == "DH":
            slot_rows = _dh_leaderboard_rows(cards, lines_by_mlbam)
        elif slot == "SP":
            slot_rows = _sp_leaderboard_rows(cards, lines_by_mlbam)
        elif slot == "RP":
            slot_rows = _rp_leaderboard_rows(cards, lines_by_mlbam)
        else:
            built = _slot_daily_pp_rows(
                slot_rows_cache,
                pool_key="all",
                cards=cards,
                slot=slot,
                game_date=day,
                lines_by_mlbam=lines_by_mlbam,
            )
            slot_rows = [
                _entry_from_card(
                    cards_by_id[int(r["card_id"])],
                    pp_today=_pp_int(float(r["pp_total"])),
                )
                for r in built
                if _pp_int(float(r["pp_total"])) > 0
            ]
        top_by_slot[slot] = _top_n(slot_rows, 10)

    return {
        "season": season,
        "date": day.isoformat(),
        "slate_date": active_slate.isoformat(),
        "scoring_slate": scoring_slate,
        "saved_roster": saved_meta,
        "active_cards_today": len(ranking_pool),
        "my_roster": my_roster,
        "top_overall": top_overall,
        "top_by_slot": top_by_slot,
    }
