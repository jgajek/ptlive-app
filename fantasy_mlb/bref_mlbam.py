"""Resolve Baseball-Reference style ids (``brefid``) to MLBAM person ids via Stats API search."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Any

from fantasy_mlb.mlb_api import MlbStatsClient


def _fold(s: str) -> str:
    n = unicodedata.normalize("NFKD", s or "")
    return "".join(ch for ch in n if not unicodedata.combining(ch)).lower().strip()


def _first_token_match(card_first: str, person: dict[str, Any]) -> bool:
    cf = _fold(card_first)
    if not cf:
        return True
    for key in ("useName", "firstName", "nameFirstLast", "fullName"):
        val = person.get(key)
        if isinstance(val, str) and _fold(val).startswith(cf[: min(3, len(cf))]):
            return True
    return _fold(person.get("firstName") or "") == cf or cf in _fold(person.get("fullName") or "")


def resolve_card_to_mlbam(
    client: MlbStatsClient,
    card: dict[str, Any],
) -> tuple[int | None, str]:
    """
    Return (mlbam_id, note). Uses ``/people/search`` + DOB + first-name heuristics.
    """
    last = (card.get("last_name") or "").strip()
    first = (card.get("first_name") or "").strip()
    birth_iso = card.get("birth_date_iso")
    if not last:
        return None, "empty_last_name"

    people = client.people_search(last)
    if not people:
        return None, "search_empty"

    dob_matches = [p for p in people if birth_iso and p.get("birthDate") == birth_iso]
    pool = dob_matches if dob_matches else people

    narrowed = [p for p in pool if _fold(p.get("lastName") or "") == _fold(last)]
    if not narrowed:
        narrowed = pool

    if birth_iso:
        final = [p for p in narrowed if p.get("birthDate") == birth_iso]
        if len(final) == 1:
            return int(final[0]["id"]), "ok_dob_unique"
        if len(final) > 1:
            fn_hits = [p for p in final if _first_token_match(first, p)]
            if len(fn_hits) == 1:
                return int(fn_hits[0]["id"]), "ok_dob_firstname"
            return None, "ambiguous_dob"

    if len(narrowed) == 1 and _first_token_match(first, narrowed[0]):
        return int(narrowed[0]["id"]), "ok_lastname_unique"

    fn_hits = [p for p in narrowed if _first_token_match(first, p)]
    if len(fn_hits) == 1:
        return int(fn_hits[0]["id"]), "ok_name_match"

    return None, "ambiguous_or_no_match"


def load_bref_cache(path: Path) -> dict[str, int]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {str(k): int(v) for k, v in data.items()}


def save_bref_cache(path: Path, cache: dict[str, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(sorted(cache.items())), indent=2), encoding="utf-8")


def resolve_with_cache(
    client: MlbStatsClient,
    card: dict[str, Any],
    cache: dict[str, int],
    cache_path: Path,
) -> tuple[int | None, str]:
    bref = (card.get("brefid") or "").strip()
    if not bref:
        return None, "empty_bref"
    if bref in cache:
        return cache[bref], "cached"
    pid, note = resolve_card_to_mlbam(client, card)
    if pid is not None:
        cache[bref] = pid
        save_bref_cache(cache_path, cache)
    return pid, note
