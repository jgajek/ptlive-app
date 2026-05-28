"""Tests for roster assignment validation."""

from ptlive.roster.assignment_validate import validate_roster_assignments
from ptlive.roster.rules import ALL_SLOTS


def _card(card_id: int, *, value: int = 85, pos: str = "2", bref: str | None = None) -> dict:
    return {
        "card_id": card_id,
        "card_value": value,
        "position_code": pos,
        "pitcher_subtype": None,
        "is_two_way": False,
        "brefid": bref,
        "player_name": f"Player {card_id}",
    }


def test_validate_full_valid_roster() -> None:
    assignments = {slot: i + 1 for i, slot in enumerate(ALL_SLOTS)}
    cards = {
        i + 1: _card(
            i + 1,
            value=70 + (i % 20),
            pos="1" if slot.startswith("SP") or slot.startswith("RP") else "2",
            bref=f"player{i:02d}",
        )
        for i, slot in enumerate(ALL_SLOTS)
    }
    for i, slot in enumerate(ALL_SLOTS):
        cid = i + 1
        if slot in ("SP1", "SP2"):
            cards[cid]["position_code"] = "1"
            cards[cid]["pitcher_subtype"] = "SP"
        elif slot in ("RP1", "RP2"):
            cards[cid]["position_code"] = "1"
            cards[cid]["pitcher_subtype"] = "RP"

    result = validate_roster_assignments(assignments, cards)
    assert result["valid"] is True
    assert result["violations"] == []


def test_validate_rejects_incomplete_roster() -> None:
    assignments = {"C": 1}
    cards = {1: _card(1)}
    result = validate_roster_assignments(assignments, cards)
    assert result["valid"] is False
    assert any("Missing" in v for v in result["violations"])
