"""MLB game status helpers (Stats API abstract + detailed states)."""

from __future__ import annotations

_FINISHED_ABSTRACT = frozenset({"Final", "Game Over"})


def is_game_in_progress(
    abstract_game_state: str | None,
    detailed_state: str | None = None,
) -> bool:
    """
    True when a game has started and is not complete.

    Used for PP tooltips / leaderboard LIVE badges. Do not treat Preview or
    Scheduled games as live merely because they are not Final.
    """
    abstract = str(abstract_game_state or "").strip()
    if abstract == "Live":
        return True
    if abstract in _FINISHED_ABSTRACT or abstract == "Preview":
        return False
    detailed = str(detailed_state or "").strip().lower()
    if detailed == "in progress":
        return True
    return False
