"""
PT Live roster slots, eligibility, and tier caps.

Aligned with ``fantasy_mlb.optimal_pt_roster`` / ``ptlive_web.rules``.
"""

from __future__ import annotations

from typing import Any

SLOTS: tuple[str, ...] = (
    "C",
    "1B",
    "2B",
    "3B",
    "SS",
    "LF",
    "CF",
    "RF",
    "DH",
    "UTIL1",
    "UTIL2",
    "SP1",
    "SP2",
    "RP1",
    "RP2",
)

ALL_SLOTS = SLOTS

SLOT_POS_CODE: dict[str, str] = {
    "C": "2",
    "1B": "3",
    "2B": "4",
    "3B": "5",
    "SS": "6",
    "LF": "7",
    "CF": "8",
    "RF": "9",
}

OOTP_SP_ROLE_CODES: frozenset[str] = frozenset({"11"})
OOTP_RP_ROLE_CODES: frozenset[str] = frozenset({"12", "13"})

PITCHER_SUBTYPE_TO_ROLE: dict[str, str] = {
    "SP": "11",
    "RP": "12",
    "CL": "13",
}

CAP_PERFECT = 2
CAP_DIAMOND = 3
CAP_GOLD = 4

OHTANI_BREF_IDS: frozenset[str] = frozenset({"ohtansh01"})


def pitcher_role_code(position_code: str, pitcher_subtype: str | None) -> str:
    if (position_code or "").strip() != "1":
        return ""
    sub = (pitcher_subtype or "").strip().upper()
    return PITCHER_SUBTYPE_TO_ROLE.get(sub, "")


def is_two_way_player(*, is_two_way: bool, brefid: str | None) -> bool:
    """Two-way / Ohtani: may fill DH, UTIL, or SP (not RP) regardless of carded P position."""
    if is_two_way:
        return True
    b = (brefid or "").strip()
    return bool(b and b in OHTANI_BREF_IDS)


def is_sp_pool_card(
    *,
    position_code: str,
    pitcher_subtype: str | None,
    is_two_way: bool = False,
    brefid: str | None = None,
) -> bool:
    """True for SP pool / SP1–SP2 slot eligibility (incl. two-way e.g. Ohtani on a DH card)."""
    return eligible_for_slot(
        position_code=position_code,
        pitcher_subtype=pitcher_subtype,
        slot="SP1",
        is_two_way=is_two_way,
        brefid=brefid,
    )


def eligible_for_slot(
    *,
    position_code: str,
    pitcher_subtype: str | None,
    slot: str,
    is_two_way: bool = False,
    brefid: str | None = None,
) -> bool:
    pos = (position_code or "").strip()
    pr = pitcher_role_code(pos, pitcher_subtype)
    tw = is_two_way_player(is_two_way=is_two_way, brefid=brefid)

    if slot in ("DH", "UTIL1", "UTIL2"):
        if tw:
            return True
        return pos != "1"
    if slot in ("SP1", "SP2"):
        if tw:
            return True
        return pos == "1" and pr in OOTP_SP_ROLE_CODES
    if slot in ("RP1", "RP2"):
        return pos == "1" and pr in OOTP_RP_ROLE_CODES
    return pos == SLOT_POS_CODE.get(slot, "")


def pp_for_slot(
    *,
    slot: str,
    pp_bat: float,
    pp_sp: float,
    pp_rp: float,
) -> float:
    if slot in ("SP1", "SP2"):
        return pp_sp
    if slot in ("RP1", "RP2"):
        # Historical 7d: sum SP + RP game totals (spot starts land in pp_sp). Daily projections
        # store only one bucket; the other is zero.
        return pp_sp + pp_rp
    return pp_bat


def roster_valid(assigned: list[dict[str, Any]]) -> bool:
    from ptlive.roster.tier_slots import roster_tier_valid

    return roster_tier_valid(assigned)


def tier_violations(assigned: list[dict[str, Any]]) -> list[str]:
    from ptlive.roster.tier_slots import tier_violations as _violations

    return _violations(assigned)


def tier_slot_usage(assigned: list[dict[str, Any]]) -> dict[str, Any]:
    from ptlive.roster.tier_slots import tier_slot_usage_summary

    return tier_slot_usage_summary(assigned)


def would_roster_accept_card(
    assigned: list[dict[str, Any]],
    new_card: dict[str, Any],
) -> bool:
    from ptlive.roster.tier_slots import would_remain_valid

    return would_remain_valid(assigned, new_card)
