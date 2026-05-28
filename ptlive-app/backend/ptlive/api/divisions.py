"""MLB division id → league / division labels (Stats API ids)."""

from __future__ import annotations

DIVISION_META: dict[int, tuple[str, str]] = {
    200: ("American League", "West"),
    201: ("American League", "East"),
    202: ("American League", "Central"),
    203: ("National League", "West"),
    204: ("National League", "East"),
    205: ("National League", "Central"),
}


def division_label(division_id: int | None) -> str | None:
    if division_id is None:
        return None
    meta = DIVISION_META.get(division_id)
    if not meta:
        return f"Division {division_id}"
    league, div = meta
    short = "AL" if league.startswith("American") else "NL"
    return f"{short} {div}"
