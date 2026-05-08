"""
Starting vs relief pitcher projection rankings from projections_joined_live.csv.

Uses OOTP Live ``live_position`` == 1 (pitcher) and numeric ``Pitcher Role`` export
codes (11 = SP, 12/13 = relief). ``proj_pp_pitching`` / ``proj_pp_total`` are
recomputed with SP or RP scoring rules for each file.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any

from fantasy_mlb.rotowire_live_projections import (
    OOTP_LIVE_EXPORT_RP_ROLE_CODES,
    OOTP_LIVE_EXPORT_SP_ROLE_CODES,
    pitch_row_from_joined_csv,
    projected_batter_pp,
    projected_pitcher_pp,
    row_has_batting,
)


def _enriched_row(r: dict[str, str], *, is_sp: bool) -> dict[str, Any]:
    """Copy row with PP columns recomputed for the given role."""
    pitch_row = pitch_row_from_joined_csv(r)
    pp_pit, _ = projected_pitcher_pp(pitch_row, is_sp=is_sp)

    bat_list = [""] * 27
    for idx, key in (
        (4, "proj_ab"),
        (5, "proj_h"),
        (7, "proj_2b"),
        (8, "proj_3b"),
        (9, "proj_r"),
        (10, "proj_hr_bat"),
        (11, "proj_rbi"),
        (12, "proj_sb"),
        (13, "proj_bb_bat"),
    ):
        bat_list[idx] = (r.get(key) or "").strip()
    pp_bat, _ = projected_batter_pp(bat_list) if row_has_batting(bat_list) else (0.0, {})

    out: dict[str, Any] = dict(r)
    out["proj_pp_pitching"] = f"{round(pp_pit, 4)}"
    out["proj_pp_batting"] = f"{round(pp_bat, 4)}"
    out["proj_pp_total"] = f"{round(pp_bat + pp_pit, 4)}"
    out["pitcher_role_used"] = "SP" if is_sp else "RP"
    out["_sort_pp"] = pp_bat + pp_pit
    return out


def write_sp_rp_files(*, input_csv: Path, output_dir: Path) -> tuple[int, int]:
    raw = input_csv.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(raw) < 2:
        return 0, 0

    reader = csv.DictReader(raw)
    fieldnames_in = list(reader.fieldnames or [])
    rows = list(reader)

    sp_rows: list[dict[str, Any]] = []
    rp_rows: list[dict[str, Any]] = []

    for r in rows:
        if (r.get("live_match") or "").strip().lower() != "yes":
            continue
        if (r.get("live_position") or "").strip() != "1":
            continue
        role = (r.get("live_pitcher_role") or "").strip().upper()
        if role in OOTP_LIVE_EXPORT_SP_ROLE_CODES:
            sp_rows.append(_enriched_row(r, is_sp=True))
        elif role in OOTP_LIVE_EXPORT_RP_ROLE_CODES:
            rp_rows.append(_enriched_row(r, is_sp=False))

    output_dir.mkdir(parents=True, exist_ok=True)
    out_fields = ["rank"] + fieldnames_in

    def write(label: str, bucket: list[dict[str, Any]]) -> int:
        bucket.sort(key=lambda x: x["_sort_pp"], reverse=True)
        path = output_dir / f"{label}.csv"
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=out_fields, extrasaction="ignore")
            w.writeheader()
            for i, row in enumerate(bucket, start=1):
                row_out = dict(row)
                row_out["rank"] = i
                w.writerow(row_out)
        return len(bucket)

    n_sp = write("SP", sp_rows)
    n_rp = write("RP", rp_rows)
    return n_sp, n_rp


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write SP.csv and RP.csv from projections_joined_live.")
    ap.add_argument("--input", type=Path, default=Path("data/projections_joined_live.csv"))
    ap.add_argument("--output-dir", type=Path, default=Path("data/projections_by_position"))
    args = ap.parse_args(argv)

    if not args.input.is_file():
        print(f"Missing input: {args.input}")
        return 1

    n_sp, n_rp = write_sp_rp_files(input_csv=args.input, output_dir=args.output_dir)
    print(f"Wrote {args.output_dir}/SP.csv ({n_sp} rows), RP.csv ({n_rp} rows).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
