"""Build unambiguous MLBAM ↔ bbref pairs from pybaseball's Chadwick register."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CrosswalkRow:
    brefid: str
    mlbam_id: int
    name_first: str | None
    name_last: str | None
    source: str = "chadwick"


def configure_pybaseball_cache(cache_dir: Path) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    os.environ["PYBASEBALL_CACHE_DIR"] = str(cache_dir.resolve())


def fetch_unambiguous_chadwick_pairs(
    *, cache_dir: Path
) -> tuple[list[CrosswalkRow], int, int]:
    """
    Return 1:1 ``key_bbref`` ↔ ``key_mlbam`` rows from the Chadwick register.

    Also returns (raw_row_count, ambiguous_excluded_count).
    """
    configure_pybaseball_cache(cache_dir)
    from pybaseball import chadwick_register

    df = chadwick_register()
    if df.empty:
        return [], 0, 0

    sub = df.dropna(subset=["key_mlbam", "key_bbref"]).copy()
    sub["key_mlbam"] = sub["key_mlbam"].astype(int)
    sub["key_bbref"] = sub["key_bbref"].astype(str).str.strip()
    sub = sub[sub["key_bbref"] != ""]
    sub = sub.drop_duplicates(subset=["key_bbref", "key_mlbam"])
    raw_count = len(sub)

    bbref_to_mlbam: dict[str, set[int]] = {}
    mlbam_to_bbref: dict[int, set[str]] = {}
    names: dict[str, tuple[str | None, str | None]] = {}

    for _, row in sub.iterrows():
        bref = str(row["key_bbref"])
        mlbam = int(row["key_mlbam"])
        bbref_to_mlbam.setdefault(bref, set()).add(mlbam)
        mlbam_to_bbref.setdefault(mlbam, set()).add(bref)
        if bref not in names:
            first = row.get("name_first")
            last = row.get("name_last")
            names[bref] = (
                str(first).strip() if first == first and str(first).strip() else None,
                str(last).strip() if last == last and str(last).strip() else None,
            )

    out: list[CrosswalkRow] = []
    for bref, mlbams in bbref_to_mlbam.items():
        if len(mlbams) != 1:
            continue
        mlbam = next(iter(mlbams))
        bbrefs = mlbam_to_bbref.get(mlbam, set())
        if len(bbrefs) != 1 or next(iter(bbrefs)) != bref:
            continue
        first, last = names.get(bref, (None, None))
        out.append(
            CrosswalkRow(
                brefid=bref,
                mlbam_id=mlbam,
                name_first=first,
                name_last=last,
            )
        )

    out.sort(key=lambda r: (r.brefid,))
    excluded = raw_count - len(out)
    return out, raw_count, excluded
