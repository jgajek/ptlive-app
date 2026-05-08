"""Roster models and validation hooks for PT Live."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ptlive_web import rules


@dataclass
class CardPick:
    """One Live card placed in a PT Live slot."""

    slot: str
    brefid: str
    card_id: int
    live_rating: int
    tier_export: int
    position_code: str  # OOTP export: 1=P, 2=C, … 10=DH
    pitcher_role: str  # e.g. 11 SP, 12 RP, 13 CL — confirm in PT


@dataclass
class DailyRoster:
    """Submitted roster for one calendar competition day."""

    date_iso: str
    picks: list[CardPick] = field(default_factory=list)


def validate_unique_players(roster: DailyRoster) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for p in roster.picks:
        if p.brefid in seen:
            errors.append(f"Duplicate player: {p.brefid}")
        seen.add(p.brefid)
    return errors


def validate_slot_count(roster: DailyRoster) -> list[str]:
    errors: list[str] = []
    if len(roster.picks) != rules.ROSTER_SIZE:
        errors.append(f"Expected {rules.ROSTER_SIZE} picks, got {len(roster.picks)}")
    slots = [p.slot for p in roster.picks]
    if len(slots) != len(set(slots)):
        errors.append("Duplicate slot assignment")
    for req in rules.ALL_SLOTS:
        if slots.count(req) != 1:
            errors.append(f"Slot {req}: expected exactly one pick")
    return errors


def validate_ohtani(roster: DailyRoster) -> list[str]:
    ohtani_picks = [p for p in roster.picks if p.brefid in rules.OHTANI_BREF_IDS]
    if len(ohtani_picks) > 1:
        return ["Shohei Ohtani may occupy at most one roster slot"]
    return []


def validate_tier_caps(roster: DailyRoster) -> list[str]:
    counts = {"perfect": 0, "diamond": 0, "gold": 0}
    for p in roster.picks:
        b = rules.tier_bucket(p.tier_export)
        if b:
            counts[b] += 1
    errors: list[str] = []
    if counts["perfect"] > rules.MAX_PERFECT:
        errors.append(f"Too many Perfect-tier cards: {counts['perfect']} > {rules.MAX_PERFECT}")
    if counts["diamond"] > rules.MAX_DIAMOND:
        errors.append(f"Too many Diamond-tier cards: {counts['diamond']} > {rules.MAX_DIAMOND}")
    if counts["gold"] > rules.MAX_GOLD:
        errors.append(f"Too many Gold-tier cards: {counts['gold']} > {rules.MAX_GOLD}")
    return errors


def validate_roster(roster: DailyRoster) -> list[str]:
    return (
        validate_slot_count(roster)
        + validate_unique_players(roster)
        + validate_ohtani(roster)
        + validate_tier_caps(roster)
    )


def roster_from_payload(body: dict[str, Any]) -> DailyRoster:
    """Parse JSON body { date, picks: [{ slot, brefid, card_id, live_rating, tier, position, pitcher_role }] }."""
    date_iso = str(body.get("date") or "")
    raw_picks = body.get("picks") or []
    picks: list[CardPick] = []
    for x in raw_picks:
        picks.append(
            CardPick(
                slot=str(x["slot"]),
                brefid=str(x["brefid"]),
                card_id=int(x["card_id"]),
                live_rating=int(x.get("live_rating") or 0),
                tier_export=int(x.get("tier") or 0),
                position_code=str(x.get("position") or ""),
                pitcher_role=str(x.get("pitcher_role") or ""),
            )
        )
    return DailyRoster(date_iso=date_iso, picks=picks)
