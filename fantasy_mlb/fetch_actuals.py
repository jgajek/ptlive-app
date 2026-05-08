"""
Download MLB Stats API data for a calendar day into ``data/actuals/<YYYY-MM-DD>/``:

  - ``schedule.json`` — full ``/schedule`` response for that date (gameType R).
  - ``manifest.json`` — compact game list + fetch metadata + per-game boxscore status.
  - ``boxscore_<gamePk>.json`` — one file per scheduled game (current API snapshot).

Default date is **yesterday** (local calendar).

Example::

  python -m fantasy_mlb.fetch_actuals
  python -m fantasy_mlb.fetch_actuals --date 2026-05-07

Then emit realized PP (same PT scoring rules)::

  python -m fantasy_mlb.realized_pp --date 2026-05-07
"""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fantasy_mlb.mlb_api import MlbStatsClient

DEFAULT_OUT_ROOT = Path("data/actuals")


def schedule_for_date(client: MlbStatsClient, *, date_iso: str) -> dict[str, Any]:
    return client.get_json(
        "/schedule",
        {"sportId": 1, "date": date_iso, "gameType": "R"},
        use_disk_cache=False,
    )


def fetch_day_actuals(
    *,
    client: MlbStatsClient,
    date_iso: str,
    out_root: Path = DEFAULT_OUT_ROOT,
) -> Path:
    """Write schedule, manifest, and per-game boxscores under ``out_root / date_iso``."""
    day_dir = out_root / date_iso
    day_dir.mkdir(parents=True, exist_ok=True)

    schedule_data = schedule_for_date(client, date_iso=date_iso)
    (day_dir / "schedule.json").write_text(
        json.dumps(schedule_data, indent=2),
        encoding="utf-8",
    )

    games: list[dict[str, Any]] = []
    for day in schedule_data.get("dates") or []:
        games.extend(day.get("games") or [])

    manifest_games: list[dict[str, Any]] = []
    for g in games:
        pk = int(g["gamePk"])
        status = g.get("status") or {}
        teams = g.get("teams") or {}
        away = (teams.get("away") or {}).get("team") or {}
        home = (teams.get("home") or {}).get("team") or {}

        entry: dict[str, Any] = {
            "gamePk": pk,
            "abstractGameState": status.get("abstractGameState"),
            "detailedState": status.get("detailedState"),
            "away_abbr": away.get("abbreviation"),
            "home_abbr": home.get("abbreviation"),
            "away_name": away.get("name"),
            "home_name": home.get("name"),
            "officialDate": g.get("officialDate"),
        }
        manifest_games.append(entry)

        try:
            box = client.boxscore(pk, use_disk_cache=False)
            (day_dir / f"boxscore_{pk}.json").write_text(
                json.dumps(box, indent=2),
                encoding="utf-8",
            )
            entry["boxscore_saved"] = True
        except Exception as exc:
            entry["boxscore_saved"] = False
            entry["boxscore_error"] = str(exc)

    manifest = {
        "date": date_iso,
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "game_count": len(manifest_games),
        "games": manifest_games,
    }
    (day_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )
    return day_dir


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Save MLB schedule + boxscores for one day under data/actuals/<date>/."
    )
    ap.add_argument(
        "--date",
        type=str,
        default=None,
        metavar="YYYY-MM-DD",
        help="Calendar date to fetch (default: yesterday, local time).",
    )
    ap.add_argument(
        "--out-root",
        type=Path,
        default=DEFAULT_OUT_ROOT,
        help=f"Parent directory for dated folders (default: {DEFAULT_OUT_ROOT}).",
    )
    ap.add_argument(
        "--cache-dir",
        type=Path,
        default=Path("data/mlb_cache"),
        help="Stats API disk cache directory.",
    )
    ap.add_argument("--delay", type=float, default=0.08, help="Seconds between HTTP requests.")
    args = ap.parse_args(argv)

    if args.date:
        date_iso = args.date.strip()
        try:
            date.fromisoformat(date_iso)
        except ValueError:
            print(f"Invalid --date {date_iso!r}; use YYYY-MM-DD.")
            return 1
    else:
        date_iso = (date.today() - timedelta(days=1)).isoformat()

    client = MlbStatsClient(cache_dir=args.cache_dir, delay_s=args.delay)
    day_dir = fetch_day_actuals(client=client, date_iso=date_iso, out_root=args.out_root)

    manifest = json.loads((day_dir / "manifest.json").read_text(encoding="utf-8"))
    saved = sum(1 for g in manifest["games"] if g.get("boxscore_saved"))
    print(f"Wrote actuals for {date_iso} → {day_dir} ({saved}/{manifest['game_count']} boxscores saved)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
