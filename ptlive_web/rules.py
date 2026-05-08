"""
PT Live posted rules (OOTP 27) — roster shape, deadlines, tier caps, scoring reference.

Scoring PP values are implemented in ``fantasy_mlb.scoring``; keep this module in sync
with any official rule changes.
"""

from __future__ import annotations

from typing import Final

# --- Roster (15 slots) ---
FIELD_SLOTS: Final[tuple[str, ...]] = ("C", "1B", "2B", "3B", "SS", "LF", "CF", "RF")
DH_SLOT: Final[str] = "DH"
UTIL_SLOTS: Final[tuple[str, ...]] = ("UTIL1", "UTIL2")
SP_SLOTS: Final[tuple[str, ...]] = ("SP1", "SP2")
RP_SLOTS: Final[tuple[str, ...]] = ("RP1", "RP2")

ALL_SLOTS: Final[tuple[str, ...]] = FIELD_SLOTS + (DH_SLOT,) + UTIL_SLOTS + SP_SLOTS + RP_SLOTS

ROSTER_SIZE: Final[int] = len(ALL_SLOTS)

# --- Eligibility (from rules text) ---
# Only Live collection cards; default carded position except DH/UTIL (any batter).
# Shohei Ohtani: eligible as SP or DH/UTIL but only one roster slot per day.
OHTANI_BREF_IDS: Final[frozenset[str]] = frozenset({"ohtansh01"})

# --- Tier caps (substitution: lower tiers may fill higher-tier slots) ---
MAX_PERFECT: Final[int] = 2
MAX_DIAMOND: Final[int] = 3
MAX_GOLD: Final[int] = 4

# Export ``tier`` column → rarity bucket for cap checks.
# **Re-verify** against in-game card frames; export samples: tier 5 @ 100 OVR, tier 2 @ mid 70s.
TIER_TO_BUCKET: Final[dict[int, str]] = {
    5: "perfect",
    4: "diamond",
    3: "gold",
}


def tier_bucket(tier_export: int) -> str | None:
    """Return perfect|diamond|gold or None if tier does not consume those caps."""
    return TIER_TO_BUCKET.get(tier_export)


# --- Deadlines (ET) ---
SUBMIT_BEFORE_FIRST_GAME_MINUTES: Final[int] = 15
NO_GAMES_DEADLINE_TIME_ET: Final[str] = "07:00"
ROSTER_LOCK_CARRY_FORWARD: Final[bool] = True
LEADERBOARD_UPDATE_AFTER_ET: Final[str] = "06:00"  # prior day results
