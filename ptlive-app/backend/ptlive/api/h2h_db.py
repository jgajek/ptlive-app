"""H2H matchup percentile lookups."""

from __future__ import annotations

from typing import Any

from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.h2h.metrics import H2H_METRICS


def load_h2h_matchup_payload(
    cfg: AppConfig,
    *,
    season: int,
    hitter_mlbam_id: int,
    pitcher_mlbam_id: int,
) -> dict[str, Any] | None:
    with pg.connection(cfg) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                select metrics, matchup_rates, computed_at, savant_sync_run_id
                from h2h_matchup_percentiles
                where season = %s
                  and hitter_mlbam_id = %s
                  and pitcher_mlbam_id = %s
                """,
                (season, hitter_mlbam_id, pitcher_mlbam_id),
            )
            row = cur.fetchone()
            if not row:
                return None
            metrics_raw, rates_raw, computed_at, run_id = row

    metrics_obj = dict(metrics_raw) if metrics_raw else {}
    rates_obj = dict(rates_raw) if rates_raw else {}

    metric_rows = []
    for m in H2H_METRICS:
        pct = metrics_obj.get(m.key)
        rate = rates_obj.get(m.key)
        metric_rows.append(
            {
                "key": m.key,
                "label": m.label,
                "effective_percentile": int(round(pct)) if pct is not None else None,
                "matchup_rate": rate,
            }
        )

    return {
        "season": season,
        "hitter_mlbam_id": hitter_mlbam_id,
        "pitcher_mlbam_id": pitcher_mlbam_id,
        "computed_at": computed_at.isoformat() if computed_at else None,
        "savant_sync_run_id": str(run_id) if run_id else None,
        "metrics": metric_rows,
    }


# Roster builder Opp SP column: xBA, Barrel %, BB %, K % (effective percentiles + rates).
ROSTER_OPP_SP_H2H_KEYS: tuple[str, ...] = (
    "pct_xba",
    "pct_brl_percent",
    "pct_bb_percent",
    "pct_k_percent",
)


def _roster_h2h_slice(
    metrics_obj: dict,
    rates_obj: dict,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in ROSTER_OPP_SP_H2H_KEYS:
        pct = metrics_obj.get(key)
        rate = rates_obj.get(key)
        if pct is not None:
            out[key] = int(round(float(pct)))
        if rate is not None:
            out[f"rate_{key}"] = float(rate)
    return out if out else {}


def fetch_h2h_matchups_bulk(
    conn: Any,
    *,
    season: int,
    pairs: list[tuple[int, int]],
) -> dict[tuple[int, int], dict[str, Any]]:
    """
    Load precomputed H2H matchup slices for many (hitter_mlbam_id, pitcher_mlbam_id) pairs.
    Returns {(hitter, pitcher): {pct_xba, rate_pct_xba, ...}}.
    """
    if not pairs:
        return {}
    hitters = sorted({h for h, _ in pairs})
    pitchers = sorted({p for _, p in pairs})
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                select hitter_mlbam_id, pitcher_mlbam_id, metrics, matchup_rates
                from h2h_matchup_percentiles
                where season = %s
                  and hitter_mlbam_id = any(%s)
                  and pitcher_mlbam_id = any(%s)
                """,
                (season, hitters, pitchers),
            )
            rows = cur.fetchall()
    except Exception as exc:
        if getattr(exc, "pgcode", None) == "42P01":
            conn.rollback()
            return {}
        raise

    wanted = set(pairs)
    out: dict[tuple[int, int], dict[str, Any]] = {}
    for hid, pid, metrics_raw, rates_raw in rows:
        key = (int(hid), int(pid))
        if key not in wanted:
            continue
        metrics_obj = dict(metrics_raw) if metrics_raw else {}
        rates_obj = dict(rates_raw) if rates_raw else {}
        sliced = _roster_h2h_slice(metrics_obj, rates_obj)
        if sliced:
            out[key] = sliced
    return out


def h2h_grid_status(conn: Any, *, season: int) -> dict[str, Any]:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select count(*), max(computed_at)
                from h2h_matchup_percentiles
                where season = %s
                """,
                (season,),
            )
            count, last_at = cur.fetchone()
            return {
                "season": season,
                "pair_count": int(count or 0),
                "last_computed_at": last_at.isoformat() if last_at else None,
            }
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {"season": season, "pair_count": 0, "table_missing": True}
            raise
