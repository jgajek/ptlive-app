#!/usr/bin/env python3
"""
Save a fixed roster for a calendar slate (e.g. May 25 while builder shows May 26).

Usage (from ptlive-app, with stack running):
  docker compose exec api python /app/scripts/save_playing_slate_roster.py --slate-date 2025-05-25

Or locally with DATABASE_URL set:
  python scripts/save_playing_slate_roster.py --slate-date 2025-05-25
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

# May 25 played lineup from in-game builder (UTIL = UTIL1/UTIL2).
ROSTER_BY_SLOT: dict[str, str] = {
    "C": "Shea Langeliers",
    "1B": "Nick Kurtz",
    "2B": "Zack Gelof",
    "3B": "Miguel Vargas",
    "SS": "J.P. Crawford",
    "LF": "Randy Arozarena",
    "CF": "Julio Rodriguez",
    "RF": "Brent Rooker",
    "DH": "Shohei Ohtani",
    "UTIL1": "Byron Buxton",
    "UTIL2": "Josh Naylor",
    "SP1": "Jacob Misiorowski",
    "SP2": "Nolan McLean",
    "RP1": "Ben Brown",
    "RP2": "Abner Uribe",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--slate-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--season", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    slate = date.fromisoformat(args.slate_date)

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from ptlive.api.roster_builder_db import save_roster_for_slate
    from ptlive.config import AppConfig
    from ptlive.db import pg
    from ptlive.roster.rules import ALL_SLOTS

    cfg = AppConfig.from_env()
    season = args.season or cfg.mlb_season

    with pg.connection(cfg) as conn:
        with conn.cursor() as cur:
            assignments: dict[str, int] = {}
            missing: list[str] = []
            for slot, name in ROSTER_BY_SLOT.items():
                cur.execute(
                    """
                    select c.card_id
                    from public.pt_cards c
                    left join public.player_id_crosswalk x on x.brefid = c.brefid
                    left join public.players p on p.mlbam_id = x.mlbam_id
                    where c.season = %s
                      and (
                        lower(trim(coalesce(p.full_name, concat(c.first_name, ' ', c.last_name)))) = lower(%s)
                        or lower(trim(concat(c.first_name, ' ', c.last_name))) = lower(%s)
                      )
                    order by c.card_value desc
                    limit 1
                    """,
                    (season, name, name),
                )
                row = cur.fetchone()
                if not row:
                    missing.append(f"{slot}: {name}")
                    continue
                assignments[slot] = int(row[0])

    if missing:
        print("Could not resolve cards:", file=sys.stderr)
        for m in missing:
            print(f"  {m}", file=sys.stderr)
        return 1

    for slot in ALL_SLOTS:
        if slot not in assignments:
            print(f"Missing slot {slot}", file=sys.stderr)
            return 1

    print(f"Resolved {len(assignments)} slots for season {season} slate {slate}:")
    for slot in ALL_SLOTS:
        print(f"  {slot}: {ROSTER_BY_SLOT[slot]} -> card_id {assignments[slot]}")

    if args.dry_run:
        print("Dry run — not saving.")
        return 0

    result = save_roster_for_slate(
        cfg, season=season, slate_date=slate, assignments=assignments
    )
    if not result.get("ok"):
        print("Validation failed:", result.get("violations"), file=sys.stderr)
        return 1

    print(f"Saved at {result.get('saved_at')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
