"""
Build ``realized_pp.csv`` from saved MLB boxscores under ``data/actuals/<date>/``.

Uses the same PT PP rules as ``fantasy_mlb.scoring`` / ``fantasy_mlb.aggregate``.
Does **not** compare to projection snapshots.

  python -m fantasy_mlb.realized_pp --date 2026-05-06
  python -m fantasy_mlb.realized_pp --actuals-dir data/actuals/2026-05-06
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from fantasy_mlb.aggregate import (
    aggregate_boxscore_dicts,
    majority_team_abbr,
)

DEFAULT_ACTUALS_ROOT = Path("data/actuals")


def load_boxscores_from_day_dir(day_dir: Path) -> list[dict[str, Any]]:
    paths = sorted(day_dir.glob("boxscore_*.json"))
    out: list[dict[str, Any]] = []
    for p in paths:
        out.append(json.loads(p.read_text(encoding="utf-8")))
    return out


def write_realized_pp_csv(
    *,
    date_iso: str,
    day_dir: Path,
    output_path: Path,
) -> int:
    boxes = load_boxscores_from_day_dir(day_dir)
    if not boxes:
        raise SystemExit(f"No boxscore_*.json files under {day_dir}")

    result = aggregate_boxscore_dicts(boxes)
    rows_out: list[dict[str, Any]] = []
    for p in sorted(result.players.values(), key=lambda x: x.total_points, reverse=True):
        rows_out.append(
            {
                "date": date_iso,
                "player_id": p.player_id,
                "player_name": p.name,
                "team_abbr": majority_team_abbr(p),
                "batting_pp": round(p.batting_points, 4),
                "pitching_pp": round(p.pitching_points, 4),
                "sp_pp": round(p.sp_points, 4),
                "rp_pp": round(p.rp_points, 4),
                "total_pp": round(p.total_points, 4),
                "games_batting": p.games_batting,
                "games_pitching": p.games_pitching,
                "games_sp": p.games_sp,
                "games_rp": p.games_rp,
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows_out[0].keys()) if rows_out else []
    with output_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows_out)

    return len(rows_out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Emit realized PP CSV from data/actuals/<date>/ boxscore JSON files."
    )
    ap.add_argument(
        "--date",
        type=str,
        default=None,
        metavar="YYYY-MM-DD",
        help="Use folder <actuals-root>/<date>/ (required unless --actuals-dir is set).",
    )
    ap.add_argument(
        "--actuals-root",
        type=Path,
        default=DEFAULT_ACTUALS_ROOT,
        help=f"Parent of dated folders (default: {DEFAULT_ACTUALS_ROOT}).",
    )
    ap.add_argument(
        "--actuals-dir",
        type=Path,
        default=None,
        help="Explicit path to data/actuals/<date>/ (overrides --date + --actuals-root).",
    )
    ap.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output CSV path (default: <actuals-dir>/realized_pp.csv).",
    )
    args = ap.parse_args(argv)

    if args.actuals_dir is not None:
        day_dir = args.actuals_dir.resolve()
        date_iso = args.date or day_dir.name
    elif args.date:
        date_iso = args.date.strip()
        day_dir = (args.actuals_root / date_iso).resolve()
    else:
        ap.error("Provide --date YYYY-MM-DD or --actuals-dir path.")

    if not day_dir.is_dir():
        raise SystemExit(f"Missing directory: {day_dir}")

    out = args.output if args.output is not None else day_dir / "realized_pp.csv"
    n = write_realized_pp_csv(date_iso=date_iso, day_dir=day_dir, output_path=out)
    print(f"Wrote {n} players → {out} (from {day_dir})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
