"""
All batter projections for DH / utility picks from projections_joined_live.csv.

Includes every matched Live row whose primary OOTP position is not pitcher (``live_position`` != 1),
sorted by ``proj_pp_batting`` descending. Primary pitchers are excluded even if they have a zero batting line.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any


def write_all_batters_csv(*, input_csv: Path, output_path: Path) -> int:
    raw = input_csv.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(raw) < 2:
        return 0

    reader = csv.DictReader(raw)
    fieldnames_in = list(reader.fieldnames or [])
    rows = list(reader)

    batters: list[dict[str, Any]] = []
    for r in rows:
        if (r.get("live_match") or "").strip().lower() != "yes":
            continue
        pos = (r.get("live_position") or "").strip()
        if pos == "1":
            continue
        row_out = dict(r)
        try:
            row_out["_sort_pp"] = float(r.get("proj_pp_batting") or 0)
        except ValueError:
            row_out["_sort_pp"] = 0.0
        batters.append(row_out)

    batters.sort(key=lambda x: x["_sort_pp"], reverse=True)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    out_fields = ["rank"] + fieldnames_in

    with output_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=out_fields, extrasaction="ignore")
        w.writeheader()
        for i, row in enumerate(batters, start=1):
            out = dict(row)
            out["rank"] = i
            w.writerow(out)

    return len(batters)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write Batters.csv (DH / utility pool) from projections_joined_live.")
    ap.add_argument("--input", type=Path, default=Path("data/projections_joined_live.csv"))
    ap.add_argument(
        "--output",
        type=Path,
        default=Path("data/projections/DH.csv"),
        help="Output CSV path",
    )
    args = ap.parse_args(argv)

    if not args.input.is_file():
        print(f"Missing input: {args.input}")
        return 1

    n = write_all_batters_csv(input_csv=args.input, output_path=args.output)
    print(f"Wrote {args.output} ({n} rows).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
