"""
List today's probable starting pitchers, sorted by season SP fantasy PP/game.

  python -m fantasy_mlb.probable_sp_pp
  python -m fantasy_mlb.probable_sp_pp --date 2026-05-03 --output-csv data/today_probables.csv
"""

from __future__ import annotations

import argparse
import csv
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fantasy_mlb.aggregate import aggregate_season, rank_sp_pp_per_game
from fantasy_mlb.mlb_api import MlbStatsClient


def _mlb_calendar_today() -> date:
    try:
        return datetime.now(ZoneInfo("America/New_York")).date()
    except Exception:
        return date.today()


def schedule_day(client: MlbStatsClient, *, date_iso: str) -> list[dict[str, Any]]:
    data = client.get_json(
        "/schedule",
        {
            "sportId": 1,
            "date": date_iso,
            "gameType": "R",
            "hydrate": "probablePitcher,team",
        },
    )
    games: list[dict[str, Any]] = []
    for day in data.get("dates") or []:
        games.extend(day.get("games") or [])
    return games


def _team_abbr(game: dict[str, Any], side: str) -> str:
    team = (game.get("teams") or {}).get(side) or {}
    t = team.get("team") or {}
    return str(t.get("abbreviation") or t.get("teamName") or "").strip()


def probable_sp_rows(games: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for g in games:
        game_pk = int(g["gamePk"])
        status = (g.get("status") or {}).get("detailedState") or ""
        game_time = g.get("gameDate") or ""
        for side in ("away", "home"):
            slot = (g.get("teams") or {}).get(side) or {}
            prob = slot.get("probablePitcher") or {}
            pid = prob.get("id")
            if pid is None:
                continue
            pid = int(pid)
            name = str(prob.get("fullName") or "").strip()
            rows.append(
                {
                    "game_pk": game_pk,
                    "game_time_utc": game_time,
                    "status": status,
                    "side": side,
                    "team": _team_abbr(g, side),
                    "opponent": _team_abbr(g, "home" if side == "away" else "away"),
                    "player_id": pid,
                    "probable_name": name,
                }
            )
    return rows


def season_sp_rank_lookup(sp_ranked: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    return {int(r["player_id"]): dict(r) for r in sp_ranked}


def build_merged_rows(
    probables: list[dict[str, Any]],
    sp_by_id: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    for p in probables:
        pid = int(p["player_id"])
        stats = sp_by_id.get(pid)
        pp_g = stats["pp_per_game"] if stats else None
        sp_games = stats["games"] if stats else 0
        sp_pp = stats["sp_pp"] if stats else None
        rank = stats["rank"] if stats else None
        row = {
            **p,
            "season_sp_games": sp_games,
            "season_sp_pp": sp_pp,
            "season_sp_pp_per_game": pp_g,
            "season_sp_pp_rank": rank,
        }
        merged.append(row)

    def sort_key(r: dict[str, Any]) -> tuple[int, float, str]:
        v = r["season_sp_pp_per_game"]
        if v is None:
            return (0, float("-inf"), r["probable_name"])
        return (1, float(v), r["probable_name"])

    merged.sort(key=sort_key, reverse=True)
    return merged


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Today's probable SPs sorted by season SP PP/game.")
    ap.add_argument(
        "--date",
        type=str,
        default=None,
        help="Calendar date YYYY-MM-DD (default: today in America/New_York).",
    )
    ap.add_argument("--season", type=int, default=None, help="Season year (default: year of --date).")
    ap.add_argument("--cache-dir", type=Path, default=Path("data/mlb_cache"))
    ap.add_argument("--delay", type=float, default=0.2)
    ap.add_argument("--output-csv", type=Path, default=None)
    args = ap.parse_args(argv)

    d = date.fromisoformat(args.date) if args.date else _mlb_calendar_today()
    date_iso = d.isoformat()
    season = args.season if args.season is not None else d.year

    client = MlbStatsClient(cache_dir=args.cache_dir, delay_s=args.delay)

    games = schedule_day(client, date_iso=date_iso)
    probables = probable_sp_rows(games)

    result = aggregate_season(client, season=season)
    sp_ranked = rank_sp_pp_per_game(result, min_games=1)
    sp_lookup = season_sp_rank_lookup(sp_ranked)

    merged = build_merged_rows(probables, sp_lookup)

    print(f"Date {date_iso}  season {season}  schedule games: {len(games)}  probables: {len(merged)}")
    print(f"(Season aggregated {result.games_scored} final games.)")
    print()
    hdr = f"{'PP/G':>8} {'Rank':>5} {'G':>3}  {'Tm':>4} {'Opp':>4}  {'Pitcher':30}  {'Status':12}  gamePk"
    print(hdr)
    print("-" * len(hdr))
    for r in merged:
        ppg = r["season_sp_pp_per_game"]
        ppg_s = f"{ppg:8.3f}" if ppg is not None else "     n/a"
        rk = r["season_sp_pp_rank"]
        rk_s = f"{rk:5d}" if rk is not None else "    —"
        g = r["season_sp_games"]
        g_s = f"{g:3d}" if g else "  0"
        print(
            f"{ppg_s} {rk_s} {g_s}  {r['team']:>4} {r['opponent']:>4}  "
            f"{r['probable_name'][:30]:30}  {r['status'][:12]:12}  {r['game_pk']}"
        )

    if args.output_csv:
        args.output_csv.parent.mkdir(parents=True, exist_ok=True)
        fieldnames = [
            "sort_order",
            "season_sp_pp_per_game",
            "season_sp_pp_rank",
            "season_sp_games",
            "season_sp_pp",
            "player_id",
            "probable_name",
            "team",
            "opponent",
            "side",
            "game_pk",
            "game_time_utc",
            "status",
        ]
        with args.output_csv.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            w.writeheader()
            for i, r in enumerate(merged, start=1):
                row = {k: r.get(k) for k in fieldnames if k != "sort_order"}
                row["sort_order"] = i
                w.writerow(row)
        print()
        print(f"Wrote {args.output_csv}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
