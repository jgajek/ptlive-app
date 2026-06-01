"""Precompute H2H matchup effective percentiles for all batter×pitcher pairs.

Model:
1. Log5 on hitter-favorable raw rates → expected matchup rate.
2. Rank that rate within the hitter pool's distribution of hitter-favorable rates → effective percentile.
   The result is on the same scale as Savant's hitter percentile: "this matchup is expected
   to play like an Nth-percentile hitter on that stat."
3. Store the actual event rate (transform undone) for display next to the percentile bar.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import psycopg2.extras

from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.h2h.matchup_model import (
    compute_matchup_hf_rate,
    hf_to_event_rate,
    rank_in_distribution,
)
from ptlive.h2h.metrics import H2H_METRICS
from ptlive.h2h.pools import (
    build_league_means,
    hitter_hf_distributions,
    load_savant_role_pool,
)


def compute_matchup_grid(
    batters: dict[int, dict],
    pitchers: dict[int, dict],
    league_means: dict[str, float],
) -> tuple[
    list[int],
    list[int],
    dict[tuple[int, int], dict[str, float | None]],
    dict[tuple[int, int], dict[str, float | None]],
]:
    hitter_ids = sorted(batters.keys())
    pitcher_ids = sorted(pitchers.keys())
    pair_count = len(hitter_ids) * len(pitcher_ids)

    hitter_dists = hitter_hf_distributions(batters)

    rates_by_pair: dict[tuple[int, int], dict[str, float | None]] = {}
    pcts_by_pair: dict[tuple[int, int], dict[str, float | None]] = {}

    for hid in hitter_ids:
        h_stats = batters[hid]
        for pid in pitcher_ids:
            p_stats = pitchers[pid]
            pair_rates: dict[str, float | None] = {}
            pair_pcts: dict[str, float | None] = {}
            for metric in H2H_METRICS:
                hf = compute_matchup_hf_rate(
                    h_stats,
                    p_stats,
                    metric,
                    league_means[metric.key],
                )
                pct = rank_in_distribution(hf, hitter_dists[metric.key])
                event_rate = hf_to_event_rate(hf, metric)
                pair_rates[metric.key] = event_rate
                pair_pcts[metric.key] = pct
            rates_by_pair[(hid, pid)] = pair_rates
            pcts_by_pair[(hid, pid)] = pair_pcts

    assert len(rates_by_pair) == pair_count
    return hitter_ids, pitcher_ids, rates_by_pair, pcts_by_pair


def _build_matchup_row_values(
    *,
    season: int,
    pcts_by_pair: dict[tuple[int, int], dict[str, float | None]],
    rates_by_pair: dict[tuple[int, int], dict[str, float | None]],
    computed_at: str,
    savant_sync_run_id: UUID | None = None,
) -> list[tuple[Any, ...]]:
    rows: list[tuple[Any, ...]] = []
    for (hid, pid), pcts in pcts_by_pair.items():
        metrics_json = {
            k: round(v, 1) if v is not None else None for k, v in pcts.items()
        }
        rates = rates_by_pair.get((hid, pid), {})
        rates_json = {
            k: round(v, 5) if v is not None else None for k, v in rates.items()
        }
        rows.append(
            (
                season,
                hid,
                pid,
                psycopg2.extras.Json(metrics_json),
                psycopg2.extras.Json(rates_json),
                computed_at,
                str(savant_sync_run_id) if savant_sync_run_id else None,
            )
        )
    return rows


def replace_season_matchup_rows(
    conn: Any,
    *,
    season: int,
    pcts_by_pair: dict[tuple[int, int], dict[str, float | None]],
    rates_by_pair: dict[tuple[int, int], dict[str, float | None]],
    computed_at: str,
    savant_sync_run_id: UUID | None = None,
) -> tuple[int, int]:
    """Replace the season partition in one transaction (avoids empty grid on failure)."""
    rows = _build_matchup_row_values(
        season=season,
        pcts_by_pair=pcts_by_pair,
        rates_by_pair=rates_by_pair,
        computed_at=computed_at,
        savant_sync_run_id=savant_sync_run_id,
    )
    with conn.cursor() as cur:
        cur.execute(
            "delete from h2h_matchup_percentiles where season = %s",
            (season,),
        )
        deleted = cur.rowcount
        if rows:
            psycopg2.extras.execute_values(
                cur,
                """
                insert into h2h_matchup_percentiles (
                  season, hitter_mlbam_id, pitcher_mlbam_id,
                  metrics, matchup_rates, computed_at, savant_sync_run_id
                ) values %s
                """,
                rows,
                page_size=500,
            )
    conn.commit()
    return deleted, len(rows)


def run_h2h_precompute(
    season: int | None = None,
    *,
    savant_sync_run_id: UUID | None = None,
    cfg: AppConfig | None = None,
) -> dict[str, Any]:
    cfg = cfg or AppConfig.from_env()
    season = season or cfg.mlb_season
    computed_at = datetime.now(timezone.utc).isoformat()

    with pg.connection(cfg) as conn:
        batters = load_savant_role_pool(conn, season=season, role="batter")
        pitchers = load_savant_role_pool(conn, season=season, role="pitcher")
        if not batters or not pitchers:
            return {
                "status": "skipped",
                "season": season,
                "reason": "empty_savant_pool",
                "batters": len(batters),
                "pitchers": len(pitchers),
            }

        league_means = build_league_means(batters, pitchers)
        hitter_ids, pitcher_ids, rates_by_pair, pcts_by_pair = compute_matchup_grid(
            batters, pitchers, league_means
        )

        deleted, inserted = replace_season_matchup_rows(
            conn,
            season=season,
            pcts_by_pair=pcts_by_pair,
            rates_by_pair=rates_by_pair,
            computed_at=computed_at,
            savant_sync_run_id=savant_sync_run_id,
        )

    return {
        "status": "success",
        "season": season,
        "batters": len(hitter_ids),
        "pitchers": len(pitcher_ids),
        "pairs": inserted,
        "deleted_previous": deleted,
        "computed_at": computed_at,
        "league_means": {k: round(v, 5) for k, v in league_means.items()},
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Precompute H2H matchup percentile grid.")
    ap.add_argument("--season", type=int, default=None)
    args = ap.parse_args(argv)
    try:
        result = run_h2h_precompute(season=args.season)
        print(json.dumps(result, indent=2))
        return 0 if result.get("status") in ("success", "skipped") else 1
    except Exception as exc:
        print(f"H2H precompute failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
