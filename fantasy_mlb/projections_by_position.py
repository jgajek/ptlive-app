"""
Split projections_joined_live.csv into per-position rankings (OOTP primary Position).

OOTP defensive codes: 2=C, 3=1B, 4=2B, 5=3B, 6=SS, 7=LF, 8=CF, 9=RF.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any

OOTP_POSITION_FILES: tuple[tuple[str, str], ...] = (
    ("2", "C"),
    ("3", "1B"),
    ("4", "2B"),
    ("5", "3B"),
    ("6", "SS"),
    ("7", "LF"),
    ("8", "CF"),
    ("9", "RF"),
)


def write_position_files(
    *,
    input_csv: Path,
    output_dir: Path,
) -> dict[str, int]:
    """
    Read joined projections; write one CSV per batter field position.
    Returns label -> row count written.
    """
    raw = input_csv.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(raw) < 2:
        return {}

    reader = csv.DictReader(raw)
    fieldnames_in = list(reader.fieldnames or [])
    rows = list(reader)

    matched = [r for r in rows if (r.get("live_match") or "").strip().lower() == "yes"]
    by_code: dict[str, list[dict[str, str]]] = {code: [] for code, _ in OOTP_POSITION_FILES}

    for r in matched:
        code = (r.get("live_position") or "").strip()
        if code in by_code:
            by_code[code].append(r)

    counts: dict[str, int] = {}
    output_dir.mkdir(parents=True, exist_ok=True)
    out_fields = ["rank"] + fieldnames_in

    for code, label in OOTP_POSITION_FILES:
        bucket = by_code[code]
        bucket.sort(key=lambda x: float(x.get("proj_pp_total") or 0), reverse=True)
        path = output_dir / f"{label}.csv"
        counts[label] = len(bucket)
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=out_fields)
            w.writeheader()
            for i, row in enumerate(bucket, start=1):
                out: dict[str, Any] = dict(row)
                out["rank"] = i
                w.writerow(out)

    return counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write position-sorted projection CSVs from projections_joined_live.")
    ap.add_argument("--input", type=Path, default=Path("data/projections_joined_live.csv"))
    ap.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/projections_by_position"),
        help="Directory for C.csv, 1B.csv, ... RF.csv",
    )
    args = ap.parse_args(argv)

    if not args.input.is_file():
        print(f"Missing input: {args.input}")
        return 1

    counts = write_position_files(input_csv=args.input, output_dir=args.output_dir)
    total = sum(counts.values())
    print(f"Wrote {len(counts)} files under {args.output_dir}/ ({total} rows total).")
    for _, label in OOTP_POSITION_FILES:
        print(f"  {label}.csv: {counts.get(label, 0)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
