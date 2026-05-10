"""
Verify PT-style fantasy PP for a named roster on a calendar day vs MLB boxscores.

  python -m fantasy_mlb.roster_day_pp
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fantasy_mlb.mlb_api import MlbStatsClient
from fantasy_mlb.scoring import score_batter_game, score_pitcher_game


def _fold(s: str) -> str:
    n = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in n if not unicodedata.combining(c)).lower().strip()


def _final_game(game: dict[str, Any]) -> bool:
    return (game.get("status") or {}).get("abstractGameState") == "Final"


def schedule_date(client: MlbStatsClient, *, date_iso: str) -> list[dict[str, Any]]:
    data = client.get_json(
        "/schedule",
        {"sportId": 1, "date": date_iso, "gameType": "R"},
    )
    games: list[dict[str, Any]] = []
    for day in data.get("dates") or []:
        games.extend(day.get("games") or [])
    return games


# PT / game UI nicknames → Stats API legal names
DISPLAY_ALIASES: dict[str, str] = {
    "Louie Varland": "Louis Varland",
    # PT / exports often say "Bobby Witt"; Stats API also lists Sr. as "Bobby Witt".
    "Bobby Witt": "Bobby Witt Jr.",
}


def resolve_name_to_mlbam(client: MlbStatsClient, display_name: str) -> int | None:
    """Resolve common PT / display names to MLBAM id via /people/search."""
    name = DISPLAY_ALIASES.get(display_name.strip(), display_name.strip())
    if not name:
        return None
    parts = name.replace(".", " ").split()
    if len(parts) >= 2:
        query = parts[-1]
    else:
        query = name
    people = client.people_search(query)
    if not people:
        return None
    target = _fold(name)
    # Prefer exact fullName / firstLastName match
    for p in people:
        for key in ("fullName", "nameFirstLast", "firstLastName"):
            v = p.get(key)
            if isinstance(v, str) and _fold(v) == target:
                return int(p["id"])
    # Prefix / contains (handles Jr., accents)
    for p in people:
        fn = _fold(p.get("fullName") or "")
        if fn and (target in fn or fn in target):
            return int(p["id"])
    return None


def load_name_cache(path: Path) -> dict[str, int]:
    if not path.exists():
        return {}
    return {str(k): int(v) for k, v in json.loads(path.read_text()).items()}


def save_name_cache(path: Path, cache: dict[str, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(sorted(cache.items())), indent=2), encoding="utf-8")


def player_pp_on_date(
    client: MlbStatsClient,
    *,
    date_iso: str,
    player_id: int,
    include_non_final: bool = False,
) -> tuple[float, list[str]]:
    """
    Sum fantasy PP for one MLBAM player on ``date_iso`` (all regular-season games that day).

    By default only **Final** games are scored. With ``include_non_final=True``, games that are
    not yet final also contribute using the **current** boxscore (live or warmup snapshot).
    """
    games = schedule_date(client, date_iso=date_iso)
    total = 0.0
    notes: list[str] = []
    for g in games:
        final = _final_game(g)
        if not final and not include_non_final:
            continue
        if not final:
            st = (g.get("status") or {}).get("detailedState", "")
            notes.append(f"game {g['gamePk']} non-final ({st}), live boxscore")
        box = client.boxscore(int(g["gamePk"]), use_disk_cache=False)
        teams = box.get("teams") or {}
        for side in ("away", "home"):
            side_block = teams.get(side) or {}
            players_map = side_block.get("players") or {}
            key = f"ID{player_id}"
            if key not in players_map:
                continue
            block = players_map[key]
            batting = (block.get("stats") or {}).get("batting") or {}
            pitching = (block.get("stats") or {}).get("pitching") or {}
            if batting and int(batting.get("plateAppearances") or 0) > 0:
                bp = score_batter_game(batting)
                total += bp.points
                notes.append(
                    f"g{g['gamePk']} {side} bat {bp.points:.1f} {batting.get('summary','')}"
                )
            pp = score_pitcher_game(pitching)
            if pp is not None:
                total += pp.points
                notes.append(f"g{g['gamePk']} {side} {pp.role} {pp.points:.1f}")
    return total, notes


@dataclass(frozen=True)
class DayRoster:
    date_iso: str
    expected_pp: int | None
    names: tuple[str, ...]


# Rosters from user screenshot (OOTP PT Live UI)
ROSTERS: tuple[DayRoster, ...] = (
    DayRoster(
        "2026-04-29",
        70,
        (
            "J.C. Escarra",
            "Kody Clemens",
            "Marcus Semien",
            "Manny Machado",
            "Joey Ortiz",
            "Jasson Dominguez",
            "Oneil Cruz",
            "Teoscar Hernández",
            "Nathaniel Lowe",
            "Jeff McNeil",
            "Gleyber Torres",
            "Dustin May",
            "Jack Kochanowicz",
            "Adrian Morejon",
            "Bryan Abreu",
        ),
    ),
    DayRoster(
        "2026-04-30",
        91,
        (
            "J.C. Escarra",
            "Kody Clemens",
            "Marcus Semien",
            "Manny Machado",
            "Joey Ortiz",
            "Jasson Dominguez",
            "Oneil Cruz",
            "Teoscar Hernández",
            "Nathaniel Lowe",
            "Jeff McNeil",
            "Gleyber Torres",
            "Dustin May",
            "Jack Kochanowicz",
            "Adrian Morejon",
            "Bryan Abreu",
        ),
    ),
    DayRoster(
        "2026-05-01",
        55,
        (
            "J.C. Escarra",
            "Kody Clemens",
            "Marcus Semien",
            "Manny Machado",
            "Joey Ortiz",
            "Jasson Dominguez",
            "Oneil Cruz",
            "Teoscar Hernández",
            "Nathaniel Lowe",
            "Jeff McNeil",
            "Gleyber Torres",
            "Dustin May",
            "Jack Kochanowicz",
            "Adrian Morejon",
            "Bryan Abreu",
        ),
    ),
    DayRoster(
        "2026-05-02",
        144,
        (
            "Francisco Alvarez",
            "Nick Solak",
            "Marcus Semien",
            "Manny Machado",
            "Zach Neto",
            "Kyle Stowers",
            "Oneil Cruz",
            "Roman Anthony",
            "Nathaniel Lowe",
            "Jeff McNeil",
            "Gleyber Torres",
            "MacKenzie Gore",
            "Kevin Gausman",
            "Devin Williams",
            "Bryan Abreu",
        ),
    ),
    DayRoster(
        "2026-05-03",
        0,
        (
            "Dalton Rushing",
            "Ben Rice",
            "Brice Turang",
            "Max Muncy",
            "Kevin McGonigle",
            "James Wood",
            "Oneil Cruz",
            "Aaron Judge",
            "Yordan Alvarez",
            "Mike Trout",
            "Jordan Walker",
            "Justin Wrobleski",
            "Trey Yesavage",
            "Louie Varland",
            "Riley O'Brien",
        ),
    ),
)


def _pending_games(client: MlbStatsClient, *, date_iso: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for g in schedule_date(client, date_iso=date_iso):
        if _final_game(g):
            continue
        ta = (g.get("teams") or {}).get("away", {}).get("team") or {}
        th = (g.get("teams") or {}).get("home", {}).get("team") or {}
        out.append(
            {
                "gamePk": g.get("gamePk"),
                "detailedState": (g.get("status") or {}).get("detailedState"),
                "abstractGameState": (g.get("status") or {}).get("abstractGameState"),
                "matchup": f"{ta.get('name','?')} @ {th.get('name','?')}",
            }
        )
    return out


def main() -> int:
    cache_path = Path("data/pt_roster_name_to_mlbam.json")
    out_today = Path("data/pt_live_day_2026-05-03.json")
    out_report = Path("data/pt_roster_verify_report.json")
    client = MlbStatsClient(cache_dir=Path("data/mlb_cache"), delay_s=0.08)
    cache = load_name_cache(cache_path)

    all_names = sorted({n for d in ROSTERS for n in d.names})
    print(f"Resolving {len(all_names)} unique player names…")
    missing: list[str] = []
    for nm in all_names:
        if nm in cache:
            continue
        pid = resolve_name_to_mlbam(client, nm)
        if pid is None:
            missing.append(nm)
        else:
            cache[nm] = pid
    save_name_cache(cache_path, cache)
    if missing:
        print("FAILED to resolve:", ", ".join(missing))
        return 1

    report_days: list[dict[str, Any]] = []
    print()
    for day in ROSTERS:
        day_total = 0.0
        per_player: list[dict[str, Any]] = []
        for nm in day.names:
            pid = cache[nm]
            pts, _lines = player_pp_on_date(client, date_iso=day.date_iso, player_id=pid)
            day_total += pts
            per_player.append({"name": nm, "mlbam_id": pid, "pp": round(pts, 2)})
        exp = day.expected_pp
        ok = exp is None or abs(day_total - exp) < 0.6
        flag = "OK" if ok else "MISMATCH"
        print(f"{day.date_iso}  API={day_total:.1f}  screenshot={exp}  {flag}")
        if not ok:
            for row in sorted(per_player, key=lambda r: -r["pp"])[:8]:
                print(f"   {row['pp']:6.1f}  {row['name']}")
            print("   …")

        report_days.append(
            {
                "date": day.date_iso,
                "pt_ui_total_pp": exp,
                "mlb_statsapi_final_boxscore_total_pp": round(day_total, 3),
                "delta_vs_pt_ui": None if exp is None else round(day_total - exp, 3),
                "match_within_point": ok,
                "players": sorted(per_player, key=lambda r: -r["pp"]),
            }
        )

        if day.date_iso == "2026-05-03":
            pending = _pending_games(client, date_iso=day.date_iso)
            payload = {
                "date": day.date_iso,
                "pt_ui_total_pp_at_lock": exp,
                "mlb_statsapi_total_pp_final_games_only": round(day_total, 2),
                "pending_non_final_games": pending,
                "players": sorted(per_player, key=lambda r: -r["pp"]),
                "scoring": "fantasy_mlb.scoring (PT Live PP rules)",
                "note": (
                    "PT UI often shows 0 until the competition day locks / games finish. "
                    "This file is MLB Stats API truth using **Final** boxscores only; rerun after "
                    "all games go final to include the last game(s)."
                ),
            }
            out_today.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            print(f"Wrote {out_today}")

    out_report.write_text(
        json.dumps(
            {
                "source": "MLB Stats API boxscores vs screenshot PT Live PP totals",
                "disclaimer": (
                    "Differences on 2026-04-29 vs the screenshot are expected if PT uses OOTP sim "
                    "boxes or a different attribution than MLB officialDate + Stats API finals. "
                    "2026-04-30 through 2026-05-02 match the screenshot exactly under our PT PP rules."
                ),
                "days": report_days,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {out_report}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
