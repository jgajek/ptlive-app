"""Rebuild player_id_crosswalk from Chadwick + manual fallback."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ptlive.config import AppConfig, app_root
from ptlive.db import crosswalk as crosswalk_db
from ptlive.db import pg
from ptlive.sync.crosswalk_fetch import fetch_unambiguous_chadwick_pairs
from ptlive.sync.manual_crosswalk import (
    count_cards_missing_crosswalk,
    propose_manual_crosswalk_for_live_cards,
)


def pybaseball_cache_dir(cfg: AppConfig) -> Path:
    raw = __import__("os").environ.get("PYBASEBALL_CACHE", "").strip()
    if raw:
        return Path(raw)
    return app_root() / "data" / "pybaseball_cache"


def rebuild_crosswalk(conn: Any, cfg: AppConfig) -> dict[str, Any]:
    """
    Reload Chadwick register, recompute manual rows for live cards, ensure players exist.

    Cards link to MLBAM via ``pt_cards.brefid`` → ``player_id_crosswalk`` (no copy to pt_cards).
    """
    pairs, raw_count, excluded = fetch_unambiguous_chadwick_pairs(
        cache_dir=pybaseball_cache_dir(cfg)
    )
    chadwick_rows = crosswalk_db.refresh_chadwick_rows(conn, pairs)
    crosswalk_db.clear_manual_rows(conn)
    manual_pairs, notes = propose_manual_crosswalk_for_live_cards(
        conn, season=cfg.mlb_season
    )
    manual_by_bref = {p.brefid: p for p in manual_pairs}
    for row in crosswalk_db.load_crosswalk_manual_rows(conn):
        manual_by_bref[row.brefid] = row
    manual_pairs = list(manual_by_bref.values())
    manual_rows = crosswalk_db.upsert_manual_rows(conn, manual_pairs)
    players_inserted = crosswalk_db.ensure_players_from_crosswalk(conn)
    summary = crosswalk_db.crosswalk_summary(conn, season=cfg.mlb_season)

    from ptlive.sync.thebatx_crosswalk_sync import rebuild_thebatx_crosswalk

    thebatx = rebuild_thebatx_crosswalk(conn, cfg)

    return {
        "chadwick_rows": chadwick_rows,
        "chadwick_raw_pairs": raw_count,
        "chadwick_ambiguous_excluded": excluded,
        "manual_rows": manual_rows,
        "manual_candidates": len(manual_pairs),
        "players_inserted": players_inserted,
        "cards_missing_crosswalk": count_cards_missing_crosswalk(
            conn, season=cfg.mlb_season
        ),
        "notes": notes[:20],
        "thebatx_crosswalk": thebatx,
        **summary,
    }


def run_refresh_crosswalk() -> dict[str, Any]:
    cfg = AppConfig.from_env()
    with pg.connection(cfg) as conn:
        return rebuild_crosswalk(conn, cfg)
