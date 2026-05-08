"""
Parse Perfect Team card list CSV exports (e.g. data/pt_card_list.csv).

Live cards in PT27 exports use titles like "MLB 2026 Live SP ...".
The overall card strength is the ``Card Value`` column.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
from pathlib import Path
from typing import Any


def read_pt_card_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Return (fieldnames, rows) with // stripped from the header row."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    lines = raw.splitlines()
    if not lines:
        return [], []
    if lines[0].startswith("//"):
        lines[0] = lines[0][2:]
    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    fieldnames = list(reader.fieldnames or [])
    rows = list(reader)
    return fieldnames, rows


def _parse_int_field(row: dict[str, str], key: str) -> int | None:
    try:
        v = int(float(row.get(key) or 0))
        return v
    except ValueError:
        return None


def _birth_iso(y: int | None, m: int | None, d: int | None) -> str | None:
    if y is None or m is None or d is None or y <= 0 or m <= 0 or d <= 0:
        return None
    if m > 12 or d > 31:
        return None
    return f"{y:04d}-{m:02d}-{d:02d}"


def is_mlb_live_row(card_title: str, *, season: int) -> bool:
    title = (card_title or "").strip()
    return bool(re.match(rf"^MLB\s+{season}\s+Live\b", title, re.I))


def live_card_rows(rows: list[dict[str, str]], *, season: int) -> list[dict[str, Any]]:
    """Rows for MLB {season} Live cards with rating and ids."""
    out: list[dict[str, Any]] = []
    for r in rows:
        title = (r.get("Card Title") or "").strip()
        if not is_mlb_live_row(title, season=season):
            continue
        bref = (r.get("brefid") or "").strip()
        try:
            rating = int(float(r.get("Card Value") or 0))
        except ValueError:
            rating = 0
        try:
            card_id = int(float(r.get("Card ID") or 0))
        except ValueError:
            card_id = 0
        try:
            tier = int(float(r.get("tier") or 0))
        except ValueError:
            tier = 0
        yob, mob, dob = _parse_int_field(r, "YearOB"), _parse_int_field(r, "MonthOB"), _parse_int_field(r, "DayOB")
        birth_iso = _birth_iso(yob, mob, dob)
        out.append(
            {
                "brefid": bref,
                "live_rating": rating,
                "tier": tier,
                "card_id": card_id,
                "card_title": title,
                "first_name": (r.get("FirstName") or "").strip(),
                "last_name": (r.get("LastName") or "").strip(),
                "franchise": (r.get("Franchise") or "").strip(),
                "team": (r.get("Team") or "").strip(),
                "position": (r.get("Position") or "").strip(),
                "pitcher_role": (r.get("Pitcher Role") or "").strip(),
                "birth_year": yob,
                "birth_month": mob,
                "birth_day": dob,
                "birth_date_iso": birth_iso,
            }
        )
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Extract MLB Live card ratings from pt_card_list export.")
    ap.add_argument("--input", type=Path, default=Path("data/pt_card_list.csv"))
    ap.add_argument("--output", type=Path, default=Path("data/mlb_live_card_ratings.csv"))
    ap.add_argument("--season", type=int, default=2026, help="Match Card Title prefix MLB {season} Live")
    args = ap.parse_args(argv)

    _, rows = read_pt_card_csv(args.input)
    live = live_card_rows(rows, season=args.season)
    live.sort(key=lambda r: (-r["live_rating"], r["last_name"], r["first_name"], r["card_id"]))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "brefid",
        "live_rating",
        "tier",
        "card_id",
        "franchise",
        "team",
        "position",
        "pitcher_role",
        "first_name",
        "last_name",
        "birth_date_iso",
        "card_title",
    ]
    with args.output.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(live)

    print(f"Read {len(rows)} rows from {args.input}")
    print(f"MLB {args.season} Live cards: {len(live)}")
    print(f"Wrote {args.output}")
    print("Top 10 by live_rating:")
    for r in live[:10]:
        print(f"  {r['live_rating']:3d}  {r['brefid']:12}  {r['first_name']} {r['last_name']} ({r['franchise']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
