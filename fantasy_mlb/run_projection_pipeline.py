"""
Full daily pipeline: Rotowire × PT Live card list → projection CSVs + optimal roster.

Inputs (defaults):
  data/rotowire/mlb-daily-projections-All.csv
  data/ootp/pt_card_list.csv

Outputs under data/projections/:
  projections_joined_live.csv, C.csv … RF.csv, DH.csv, SP.csv, RP.csv,
  roster_greedy.csv, roster_linear.csv, roster_optimal.csv (best of the two)

Before overwriting, the previous contents of ``--out-dir`` are copied to
``data/projections_snapshots/<YYYY-mm-dd_HHMMSS_ffffff>/`` (override with
``--archive-root``, skip with ``--no-archive``).

Legacy fallbacks: if defaults are missing, uses data/mlb-daily-projections-All.csv and data/pt_card_list.csv.
"""

from __future__ import annotations

import argparse
import csv
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from fantasy_mlb.optimal_pt_roster import (
    build_optimal_roster,
    load_players,
    roster_total_pp,
    write_roster_csv,
)
try:
    from fantasy_mlb.roster_ilp import solve_ilp_roster
except ImportError:
    solve_ilp_roster = None
from fantasy_mlb.projections_all_batters import write_all_batters_csv
from fantasy_mlb.projections_by_position import write_position_files
from fantasy_mlb.projections_sp_rp import write_sp_rp_files
from fantasy_mlb.rotowire_live_projections import join_and_score

DEFAULT_ROTOWIRE = Path("data/rotowire/mlb-daily-projections-All.csv")
DEFAULT_CARDS = Path("data/ootp/pt_card_list.csv")
LEGACY_ROTOWIRE = Path("data/mlb-daily-projections-All.csv")
LEGACY_CARDS = Path("data/pt_card_list.csv")

DEFAULT_OUT_DIR = Path("data/projections")
DEFAULT_ARCHIVE_ROOT = Path("data/projections_snapshots")
JOINED_NAME = "projections_joined_live.csv"


def archive_previous_outputs(
    out_dir: Path,
    *,
    archive_root: Path,
) -> Path | None:
    """
    If ``out_dir`` exists and has any files, copy the whole tree into
    ``archive_root/<timestamp>/``. Returns the snapshot path, or None if nothing archived.
    """
    if not out_dir.is_dir():
        return None
    children = [p for p in out_dir.iterdir() if p.name not in (".DS_Store",)]
    if not children:
        return None
    archive_root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S_%f")
    dest = archive_root / stamp
    assert not dest.exists()
    shutil.copytree(out_dir, dest)
    print(f"Archived previous outputs → {dest}")
    return dest


def _resolve_input(path: Path, legacy: Path, label: str) -> Path:
    if path.is_file():
        return path
    if legacy.is_file():
        print(f"Note: using legacy {label} path {legacy} (standard path {path} not found).")
        return legacy
    raise FileNotFoundError(f"Missing {label}: neither {path} nor {legacy} exists.")


def _write_joined(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def run_pipeline(
    *,
    rotowire: Path,
    cards: Path,
    out_dir: Path,
    season: int,
    archive: bool = True,
    archive_root: Path | None = None,
) -> None:
    if archive:
        root = archive_root if archive_root is not None else DEFAULT_ARCHIVE_ROOT
        archive_previous_outputs(out_dir, archive_root=root)
    out_dir.mkdir(parents=True, exist_ok=True)
    joined_path = out_dir / JOINED_NAME

    rows = join_and_score(rotowire_path=rotowire, card_path=cards, season=season)
    if not rows:
        raise SystemExit("No projection rows from join; check Rotowire CSV format and paths.")
    _write_joined(joined_path, rows)

    write_position_files(input_csv=joined_path, output_dir=out_dir)
    write_sp_rp_files(input_csv=joined_path, output_dir=out_dir)
    write_all_batters_csv(input_csv=joined_path, output_path=out_dir / "DH.csv")

    players = load_players(rows)
    roster_greedy = build_optimal_roster(players)
    if solve_ilp_roster is None:
        raise SystemExit(
            "PuLP is required for roster_linear.csv / roster_optimal.csv. "
            "Install with: pip install 'pulp>=2.7,<3' (e.g. in your project .venv)."
        )
    roster_linear = solve_ilp_roster(players)

    tg = roster_total_pp(roster_greedy)
    tl = roster_total_pp(roster_linear)

    write_roster_csv(out_dir / "roster_greedy.csv", roster_greedy)
    write_roster_csv(out_dir / "roster_linear.csv", roster_linear)

    if tl >= tg:
        best_name = "linear (ILP)"
        write_roster_csv(out_dir / "roster_optimal.csv", roster_linear)
    else:
        best_name = "greedy"
        write_roster_csv(out_dir / "roster_optimal.csv", roster_greedy)

    matched = sum(1 for r in rows if r.get("live_match") == "yes")
    print(f"Wrote joined ({len(rows)} rows, {matched} Live matches) → {joined_path}")
    print(f"Wrote position files, SP.csv, RP.csv, DH.csv under {out_dir}/")
    print(f"Roster PP — greedy: {tg:.4f}, linear: {tl:.4f}; roster_optimal.csv ← {best_name}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run full Rotowire + PT Live projection pipeline.")
    ap.add_argument("--rotowire", type=Path, default=DEFAULT_ROTOWIRE)
    ap.add_argument("--cards", type=Path, default=DEFAULT_CARDS)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument(
        "--archive-root",
        type=Path,
        default=DEFAULT_ARCHIVE_ROOT,
        help=f"Parent directory for timestamped snapshots (default: {DEFAULT_ARCHIVE_ROOT}).",
    )
    ap.add_argument(
        "--no-archive",
        action="store_true",
        help="Do not copy previous --out-dir contents before writing.",
    )
    ap.add_argument("--season", type=int, default=2026)
    args = ap.parse_args(argv)

    try:
        rw = _resolve_input(args.rotowire, LEGACY_ROTOWIRE, "Rotowire projections")
        cd = _resolve_input(args.cards, LEGACY_CARDS, "PT card list")
    except FileNotFoundError as e:
        print(e)
        return 1

    run_pipeline(
        rotowire=rw,
        cards=cd,
        out_dir=args.out_dir,
        season=args.season,
        archive=not args.no_archive,
        archive_root=args.archive_root,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
