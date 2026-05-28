"""Validate a full PT Live roster assignment map before persisting."""

from __future__ import annotations

from typing import Any

from ptlive.roster.rules import ALL_SLOTS, eligible_for_slot, roster_valid, tier_violations


def _cards_for_assignments(
    assignments: dict[str, int],
    cards_by_id: dict[int, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Resolve slot → card rows; return (assigned_cards, errors)."""
    errors: list[str] = []
    assigned: list[dict[str, Any]] = []
    seen_card_ids: set[int] = set()
    seen_brefids: set[str] = set()

    for slot in ALL_SLOTS:
        card_id = assignments.get(slot)
        if card_id is None:
            errors.append(f"Missing assignment for {slot}")
            continue
        try:
            cid = int(card_id)
        except (TypeError, ValueError):
            errors.append(f"Invalid card id for {slot}")
            continue

        if cid in seen_card_ids:
            errors.append(f"Card {cid} assigned to more than one slot")
            continue
        seen_card_ids.add(cid)

        card = cards_by_id.get(cid)
        if not card:
            errors.append(f"Unknown card id {cid} ({slot})")
            continue

        bref = (card.get("brefid") or "").strip()
        if bref:
            if bref in seen_brefids:
                errors.append(
                    f"Duplicate player (brefid {bref}) — only one card per player allowed"
                )
            seen_brefids.add(bref)

        if not eligible_for_slot(
            position_code=str(card.get("position_code") or ""),
            pitcher_subtype=card.get("pitcher_subtype"),
            slot=slot,
            is_two_way=bool(card.get("is_two_way")),
            brefid=card.get("brefid"),
        ):
            name = card.get("player_name") or cid
            errors.append(f"{name} is not eligible for {slot}")

        assigned.append(card)

    if len(assigned) != len(ALL_SLOTS):
        return assigned, errors

    return assigned, errors


def validate_roster_assignments(
    assignments: dict[str, int],
    cards_by_id: dict[int, dict[str, Any]],
) -> dict[str, Any]:
    """
    Full roster must fill every slot, pass tier caps, and satisfy eligibility rules.
    """
    normalized: dict[str, int] = {}
    for slot in ALL_SLOTS:
        raw = assignments.get(slot)
        if raw is None:
            continue
        try:
            normalized[slot] = int(raw)
        except (TypeError, ValueError):
            pass

    assigned, errors = _cards_for_assignments(normalized, cards_by_id)
    tier_errs = tier_violations(assigned) if len(assigned) == len(ALL_SLOTS) else []
    all_errors = errors + tier_errs
    tier_ok = roster_valid(assigned) if len(assigned) == len(ALL_SLOTS) else False

    return {
        "valid": len(all_errors) == 0 and tier_ok and len(assigned) == len(ALL_SLOTS),
        "violations": all_errors,
        "filled_slots": len(assigned),
        "required_slots": len(ALL_SLOTS),
    }
