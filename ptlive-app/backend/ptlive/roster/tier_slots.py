"""
PT Live tier cap slots with substitution (lower tiers fill vacant higher slots).

Caps: 2 perfect, 3 diamond, 4 gold. Cards below 80 OVR do not consume premium slots.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

CAP_PERFECT = 2
CAP_DIAMOND = 3
CAP_GOLD = 4

CAPS = {"perfect": CAP_PERFECT, "diamond": CAP_DIAMOND, "gold": CAP_GOLD}


def card_rating(card: dict[str, Any]) -> int:
    return int(card.get("card_value") or 0)


def _consume_slot(rating: int, remaining: dict[str, int]) -> bool:
    """
    Assign one card to the best available slot it may use (native tier first, then up).
    """
    if rating >= 100:
        order = ("perfect",)
    elif rating >= 90:
        order = ("diamond", "perfect")
    elif rating >= 80:
        order = ("gold", "diamond", "perfect")
    else:
        return True

    for bucket in order:
        if remaining[bucket] > 0:
            remaining[bucket] -= 1
            return True
    return False


def assign_tier_slots(cards: list[dict[str, Any]]) -> tuple[dict[str, int], list[dict[str, Any]]]:
    """
    Greedy assignment (highest OVR first). Returns (slots_used, cards_that_did_not_fit).
    """
    remaining = {"perfect": CAP_PERFECT, "diamond": CAP_DIAMOND, "gold": CAP_GOLD}
    cap_cards = [c for c in cards if card_rating(c) >= 80]
    cap_cards.sort(key=card_rating, reverse=True)
    overflow: list[dict[str, Any]] = []
    for c in cap_cards:
        if not _consume_slot(card_rating(c), remaining):
            overflow.append(c)
    used = {k: CAPS[k] - remaining[k] for k in CAPS}
    return used, overflow


def roster_tier_valid(cards: list[dict[str, Any]]) -> bool:
    _, overflow = assign_tier_slots(cards)
    return len(overflow) == 0


def tier_violations(cards: list[dict[str, Any]]) -> list[str]:
    used, overflow = assign_tier_slots(cards)
    out: list[str] = []
    if overflow:
        names = ", ".join(
            (c.get("player_name") or "?") for c in overflow[:3]
        )
        extra = f" (+{len(overflow) - 3} more)" if len(overflow) > 3 else ""
        out.append(
            f"Premium tier slots full — cannot place {len(overflow)} card(s)"
            f" ({names}{extra})"
        )
    return out


def tier_slot_usage_summary(cards: list[dict[str, Any]]) -> dict[str, Any]:
    """For UI: slot consumption with substitution, not native-tier counts."""
    used, overflow = assign_tier_slots(cards)
    return {
        "used": used,
        "caps": dict(CAPS),
        "overflow_count": len(overflow),
        "valid": len(overflow) == 0,
    }


def would_remain_valid(
    assigned: list[dict[str, Any]],
    new_card: dict[str, Any],
) -> bool:
    return roster_tier_valid(assigned + [new_card])
