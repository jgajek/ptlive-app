from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from fantasy_mlb.aggregate import (
    aggregate_season,
    attach_team_and_primary_position,
    rank_batters_pp_per_game,
    rank_rp_pp_per_game,
    rank_sp_pp_per_game,
    totals_as_rows,
)
from fantasy_mlb.mlb_api import MlbStatsClient


def _write_ranking_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def _print_table(title: str, rows: list[dict[str, object]], cols: tuple[tuple[str, str, int], ...], *, limit: int) -> None:
    print()
    print(title)
    print("-" * len(title))
    for row in rows[:limit]:
        parts = []
        for key, label, width in cols:
            val = row[key]
            if isinstance(val, float):
                s = f"{val:.3f}" if key == "pp_per_game" else f"{val:.2f}"
            else:
                s = str(val)
            parts.append(s.rjust(width))
        print("  ".join(parts), row["name"])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="2026-style fantasy points from MLB Stats API boxscores.")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument(
        "--cache-dir",
        type=Path,
        default=Path("data/mlb_cache"),
        help="Directory for cached JSON responses (re-run uses cache).",
    )
    p.add_argument("--delay", type=float, default=0.25, help="Seconds between HTTP requests.")
    p.add_argument("--limit-games", type=int, default=None, help="Score only N final games (debug).")
    p.add_argument("--min-batter-games", type=int, default=1, help="Minimum batting games for batter PP/G rankings.")
    p.add_argument("--min-sp-games", type=int, default=1, help="Minimum SP appearances for starter PP/G rankings.")
    p.add_argument("--min-rp-games", type=int, default=1, help="Minimum RP appearances for reliever PP/G rankings.")
    p.add_argument("--output-csv", type=Path, default=None, help="Combined season totals (optional).")
    p.add_argument("--output-json", type=Path, default=None)
    p.add_argument("--rankings-dir", type=Path, default=Path("data/rankings"), help="Where to write PP/game CSV tables.")
    p.add_argument("--top", type=int, default=20, help="Rows to print per table.")
    p.add_argument(
        "--no-people-meta",
        action="store_true",
        help="Skip /people lookup; team falls back to most common boxscore abbreviation; position left blank.",
    )
    args = p.parse_args(argv)

    client = MlbStatsClient(cache_dir=args.cache_dir, delay_s=args.delay)
    result = aggregate_season(client, season=args.season, limit_games=args.limit_games)

    batters = rank_batters_pp_per_game(result, min_games=args.min_batter_games)
    starters = rank_sp_pp_per_game(result, min_games=args.min_sp_games)
    relievers = rank_rp_pp_per_game(result, min_games=args.min_rp_games)

    ranking_ids = sorted(
        {int(r["player_id"]) for pool in (batters, starters, relievers) for r in pool}
    )
    meta_by_id: dict[int, dict[str, str | None]] = {}
    if not args.no_people_meta and ranking_ids:
        meta_by_id = client.people_primary_meta(ranking_ids)
    attach_team_and_primary_position(batters, result, meta_by_id)
    attach_team_and_primary_position(starters, result, meta_by_id)
    attach_team_and_primary_position(relievers, result, meta_by_id)

    print(f"Season {args.season}: scored {result.games_scored} final games, skipped {result.games_skipped} non-final.")

    args.rankings_dir.mkdir(parents=True, exist_ok=True)
    rank_cols = ["rank", "player_id", "team", "position", "name", "games"]
    _write_ranking_csv(
        args.rankings_dir / "batters_pp_per_game.csv",
        batters,
        rank_cols + ["batting_pp", "pp_per_game"],
    )
    _write_ranking_csv(
        args.rankings_dir / "starting_pitchers_pp_per_game.csv",
        starters,
        rank_cols + ["sp_pp", "pp_per_game"],
    )
    _write_ranking_csv(
        args.rankings_dir / "relief_pitchers_pp_per_game.csv",
        relievers,
        rank_cols + ["rp_pp", "pp_per_game"],
    )
    print(f"Wrote PP/game rankings under {args.rankings_dir}/")

    rows = totals_as_rows(result)
    print(f"Players in totals export: {len(rows)}")

    if args.output_csv:
        args.output_csv.parent.mkdir(parents=True, exist_ok=True)
        with args.output_csv.open("w", newline="") as f:
            w = csv.DictWriter(
                f,
                fieldnames=[
                    "player_id",
                    "name",
                    "batting_pp",
                    "pitching_pp",
                    "sp_pp",
                    "rp_pp",
                    "total_pp",
                    "games_batting",
                    "games_pitching",
                    "games_sp",
                    "games_rp",
                ],
            )
            w.writeheader()
            w.writerows(rows)
        print(f"Wrote {args.output_csv}")

    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(json.dumps(rows, indent=2))
        print(f"Wrote {args.output_json}")

    _print_table(
        f"Batters (PP per game, min {args.min_batter_games} games)",
        batters,
        (
            ("rank", "#", 4),
            ("team", "Tm", 4),
            ("position", "Pos", 4),
            ("pp_per_game", "PP/G", 8),
            ("games", "G", 3),
            ("batting_pp", "PP", 8),
        ),
        limit=args.top,
    )
    _print_table(
        f"Starting pitchers (PP per SP appearance, min {args.min_sp_games} games)",
        starters,
        (
            ("rank", "#", 4),
            ("team", "Tm", 4),
            ("position", "Pos", 4),
            ("pp_per_game", "PP/G", 8),
            ("games", "G", 3),
            ("sp_pp", "PP", 8),
        ),
        limit=args.top,
    )
    _print_table(
        f"Relief pitchers (PP per RP appearance, min {args.min_rp_games} games)",
        relievers,
        (
            ("rank", "#", 4),
            ("team", "Tm", 4),
            ("position", "Pos", 4),
            ("pp_per_game", "PP/G", 8),
            ("games", "G", 3),
            ("rp_pp", "PP", 8),
        ),
        limit=args.top,
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
