"""Precompute full-season PP summaries (hitter / SP / RP) into Postgres."""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from ptlive.api.player_pp_history import (
    _pp_view_to_mode,
    _score_season_lines_to_pp_totals,
    compute_season_summary,
)
from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.season_pp import rolling_period, store


def load_season_lines_by_mlbam(conn: Any, *, season: int) -> dict[int, list[tuple[Any, Any]]]:
    """All batting/pitching lines for one season, grouped by mlbam_id."""
    by_player: dict[int, list[tuple[Any, Any]]] = defaultdict(list)
    with conn.cursor() as cur:
        cur.execute(
            """
            select mlbam_id, batting, pitching
            from public.player_game_lines
            where season = %s
              and mlbam_id is not null
            """,
            (season,),
        )
        for mlbam_id, batting, pitching in cur.fetchall():
            by_player[int(mlbam_id)].append((batting, pitching))
    return dict(by_player)


def compute_summary_rows(
    lines_by_mlbam: dict[int, list[tuple[Any, Any]]],
) -> list[tuple[int, str, dict[str, Any]]]:
    """Build insert rows for every (mlbam_id, view) with qualified season games."""
    rows: list[tuple[int, str, dict[str, Any]]] = []
    for mlbam_id, lines in lines_by_mlbam.items():
        for view in store.VIEWS:
            mode, _ = _pp_view_to_mode(view)
            totals = _score_season_lines_to_pp_totals(lines, mode=mode)
            summary = compute_season_summary(totals)
            if summary["qualified_games"]:
                rows.append((mlbam_id, view, summary))
    return rows


def run_season_pp_precompute(
    season: int | None = None,
    *,
    cfg: AppConfig | None = None,
) -> dict[str, Any]:
    cfg = cfg or AppConfig.from_env()
    season = season or cfg.mlb_season
    computed_at = datetime.now(timezone.utc).isoformat()

    with pg.connection(cfg) as conn:
        lines_by_mlbam = load_season_lines_by_mlbam(conn, season=season)
        if not lines_by_mlbam:
            return {
                "status": "skipped",
                "season": season,
                "reason": "no_player_game_lines",
            }

        summary_rows = compute_summary_rows(lines_by_mlbam)
        deleted = store.delete_season_rows(conn, season=season)
        inserted = store.upsert_summary_rows(
            conn,
            season=season,
            rows=summary_rows,
            computed_at=computed_at,
        )
        rolling = rolling_period.run_rolling_period_precompute(
            conn, season=season, computed_at=computed_at
        )

    players = len(lines_by_mlbam)
    return {
        "status": "success",
        "season": season,
        "players_with_lines": players,
        "rows_upserted": inserted,
        "deleted_previous": deleted,
        "rolling_period": rolling,
        "computed_at": computed_at,
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Precompute season PP summary rows.")
    ap.add_argument("--season", type=int, default=None)
    args = ap.parse_args(argv)
    try:
        result = run_season_pp_precompute(season=args.season)
        print(json.dumps(result, indent=2))
        return 0 if result.get("status") in ("success", "skipped") else 1
    except Exception as exc:
        print(f"Season PP precompute failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
