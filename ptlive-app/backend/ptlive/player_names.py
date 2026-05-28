"""Normalize player names for Odds API ↔ PT Live card matching."""

from __future__ import annotations

import unicodedata

JOIN_NAME_ALIASES: dict[str, str] = {
    "louie varland": "louis varland",
}


def normalize_match_name(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace(".", "").replace("-", " ")
    for suf in (" jr", " sr", " iii", " ii", " iv"):
        if s.endswith(suf):
            s = s[: -len(suf)].strip()
    return " ".join(s.split())


def collapse_middle_initials(normalized: str) -> str:
    parts = normalized.split()
    if len(parts) < 3:
        return normalized
    out: list[str] = []
    i = 0
    while i < len(parts):
        if (
            i > 0
            and len(parts[i - 1]) >= 2
            and len(parts[i]) == 1
            and parts[i].isalpha()
        ):
            j = i
            while j < len(parts) and len(parts[j]) == 1 and parts[j].isalpha():
                j += 1
            if j < len(parts) and len(parts[j]) >= 2:
                i = j
                continue
        out.append(parts[i])
        i += 1
    return " ".join(out)


def join_lookup_name(full_name: str) -> str:
    n = collapse_middle_initials(normalize_match_name(full_name))
    return JOIN_NAME_ALIASES.get(n, n)
