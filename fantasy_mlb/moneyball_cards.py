"""
Find PT "moneyball" Live cards: card value (OVR) in Silver band or lower (default <= 79)
with elite fantasy PP/game vs league peers over a minimum game sample.

  python -m fantasy_mlb.moneyball_cards --output data/moneyball_live_cards.csv
"""

from __future__ import annotations

import argparse
import csv
import statistics
from pathlib import Path
from typing import Any

from fantasy_mlb.aggregate import aggregate_season
from fantasy_mlb.bref_mlbam import load_bref_cache, resolve_with_cache, save_bref_cache
from fantasy_mlb.mlb_api import MlbStatsClient
from fantasy_mlb.pt_card_export import live_card_rows, read_pt_card_csv


def _percentile_threshold(values: list[float], pct: float) -> float:
    xs = sorted(values)
    if not xs:
        return 0.0
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * (pct / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    if lo == hi:
        return xs[lo]
    return xs[lo] + (k - lo) * (xs[hi] - xs[lo])


def _league_ppg_thresholds(
    players: dict[int, Any],
    *,
    min_b: int,
    min_sp: int,
    min_rp: int,
    pct: float,
) -> tuple[float, float, float]:
    b_vals = [
        p.batting_points / p.games_batting
        for p in players.values()
        if p.games_batting >= min_b and p.games_batting > 0
    ]
    sp_vals = [p.sp_points / p.games_sp for p in players.values() if p.games_sp >= min_sp and p.games_sp > 0]
    rp_vals = [p.rp_points / p.games_rp for p in players.values() if p.games_rp >= min_rp and p.games_rp > 0]
    return _percentile_threshold(b_vals, pct), _percentile_threshold(sp_vals, pct), _percentile_threshold(rp_vals, pct)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Moneyball Live cards: low OVR, high PP/game.")
    ap.add_argument("--cards", type=Path, default=Path("data/pt_card_list.csv"))
    ap.add_argument("--season", type=int, default=2026)
    ap.add_argument("--max-card-value", type=int, default=79, help="Silver 70-79 or lower (<=79).")
    ap.add_argument("--percentile", type=float, default=75.0, help="PP/game must reach this league percentile.")
    ap.add_argument("--min-batter-games", type=int, default=12)
    ap.add_argument("--min-sp-games", type=int, default=4)
    ap.add_argument("--min-rp-games", type=int, default=10)
    ap.add_argument("--cache-dir", type=Path, default=Path("data/mlb_cache"))
    ap.add_argument("--bref-cache", type=Path, default=Path("data/mlb_bref_to_mlbam.json"))
    ap.add_argument("--output", type=Path, default=Path("data/moneyball_live_cards.csv"))
    ap.add_argument("--delay", type=float, default=0.2)
    ap.add_argument(
        "--limit-resolutions",
        type=int,
        default=None,
        help="Resolve at most N unique brefids (debug / partial run).",
    )
    args = ap.parse_args(argv)

    _, rows = read_pt_card_csv(args.cards)
    live = live_card_rows(rows, season=args.season)
    value_cards = [c for c in live if int(c.get("live_rating") or 0) <= args.max_card_value]

    # Prefer the lowest OVR card per bref as the representative "deal" card.
    by_bref_card: dict[str, dict[str, Any]] = {}
    for c in value_cards:
        bref = c["brefid"]
        if bref not in by_bref_card or int(c["live_rating"]) < int(by_bref_card[bref]["live_rating"]):
            by_bref_card[bref] = c

    client = MlbStatsClient(cache_dir=args.cache_dir, delay_s=args.delay)
    bref_map = load_bref_cache(args.bref_cache)

    unique_brefs = list(by_bref_card.keys())
    if args.limit_resolutions is not None:
        unique_brefs = unique_brefs[: args.limit_resolutions]

    print(f"Resolving MLBAM ids for {len(unique_brefs)} brefids (value<={args.max_card_value})…")
    by_bref: dict[str, dict[str, Any]] = {}
    for bref in unique_brefs:
        c = by_bref_card[bref]
        pid, note = resolve_with_cache(client, c, bref_map, args.bref_cache)
        by_bref[bref] = {**c, "mlbam_resolve_note": note, "mlbam_id": pid}

    save_bref_cache(args.bref_cache, bref_map)

    print("Aggregating season boxscores for PP…")
    agg = aggregate_season(client, season=args.season)
    thr_b, thr_sp, thr_rp = _league_ppg_thresholds(
        agg.players,
        min_b=args.min_batter_games,
        min_sp=args.min_sp_games,
        min_rp=args.min_rp_games,
        pct=args.percentile,
    )
    print(
        f"League PP/G {args.percentile:g}th pct (min games B/SP/RP "
        f"{args.min_batter_games}/{args.min_sp_games}/{args.min_rp_games}): "
        f"bat={thr_b:.3f} SP={thr_sp:.3f} RP={thr_rp:.3f}"
    )

    hits: list[dict[str, Any]] = []
    for bref, meta in by_bref.items():
        pid = meta.get("mlbam_id")
        if pid is None:
            continue
        p = agg.players.get(int(pid))
        if not p:
            continue
        roles: list[str] = []
        b_pg = p.batting_points / p.games_batting if p.games_batting else None
        sp_pg = p.sp_points / p.games_sp if p.games_sp else None
        rp_pg = p.rp_points / p.games_rp if p.games_rp else None

        elite_b = (
            p.games_batting >= args.min_batter_games and b_pg is not None and b_pg >= thr_b
        )
        elite_sp = p.games_sp >= args.min_sp_games and sp_pg is not None and sp_pg >= thr_sp
        elite_rp = p.games_rp >= args.min_rp_games and rp_pg is not None and rp_pg >= thr_rp
        if elite_b:
            roles.append("bat")
        if elite_sp:
            roles.append("SP")
        if elite_rp:
            roles.append("RP")
        if not roles:
            continue

        hits.append(
            {
                "brefid": bref,
                "mlbam_id": pid,
                "name": p.name,
                "live_rating": meta["live_rating"],
                "tier_export": meta.get("tier"),
                "franchise": meta.get("franchise"),
                "moneyball_roles": "+".join(roles),
                "bat_pp_g": round(b_pg, 3) if b_pg is not None else "",
                "bat_g": p.games_batting,
                "sp_pp_g": round(sp_pg, 3) if sp_pg is not None else "",
                "sp_g": p.games_sp,
                "rp_pp_g": round(rp_pg, 3) if rp_pg is not None else "",
                "rp_g": p.games_rp,
                "thr_bat": round(thr_b, 3),
                "thr_sp": round(thr_sp, 3),
                "thr_rp": round(thr_rp, 3),
                "card_title": meta.get("card_title"),
                "resolve_note": meta.get("mlbam_resolve_note"),
            }
        )

    hits.sort(
        key=lambda r: (
            max(
                float(r["bat_pp_g"] or 0),
                float(r["sp_pp_g"] or 0),
                float(r["rp_pp_g"] or 0),
            ),
            -int(r["live_rating"]),
        ),
        reverse=True,
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "brefid",
        "mlbam_id",
        "name",
        "live_rating",
        "tier_export",
        "franchise",
        "moneyball_roles",
        "bat_pp_g",
        "bat_g",
        "sp_pp_g",
        "sp_g",
        "rp_pp_g",
        "rp_g",
        "thr_bat",
        "thr_sp",
        "thr_rp",
        "card_title",
        "resolve_note",
    ]
    with args.output.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(hits)

    unresolved = sum(1 for m in by_bref.values() if m.get("mlbam_id") is None)
    print(f"Candidates (elite PP/G, card value<={args.max_card_value}): {len(hits)}")
    print(f"Unresolved bref→MLBAM in value band: {unresolved}")
    print(f"Wrote {args.output} ({len(hits)} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
