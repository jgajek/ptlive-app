"""Cache generation tokens for client-side IndexedDB invalidation."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ptlive.api.integrations_db import latest_pt_card_import, latest_savant_sync
from ptlive.api.roster_builder_db import (
    _iso_ts,
    _latest_sync_finished_at,
    _max_rotowire_imported_at,
    _max_thebatx_imported_at,
)
from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.roster.daily_pp import scoring_day_et, today_et
from ptlive.season_pp import rolling_store, store


def _version_token(parts: dict[str, str | None]) -> str:
    canonical = json.dumps(parts, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:16]


def _max_saved_roster_at(conn: Any, *, season: int) -> str | None:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select max(saved_at)
                from public.saved_rosters
                where season = %s
                """,
                (season,),
            )
            row = cur.fetchone()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return None
            raise
    return _iso_ts(row[0]) if row and row[0] else None


def _h2h_pair_count(conn: Any, *, season: int) -> str:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select count(*)::text
                from public.h2h_matchup_percentiles
                where season = %s
                """,
                (season,),
            )
            row = cur.fetchone()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return "0"
            raise
    return str(row[0]) if row else "0"


def build_cache_versions(cfg: AppConfig) -> dict[str, Any]:
    season = cfg.mlb_season
    calendar_day = today_et().isoformat()
    scoring_day = scoring_day_et().isoformat()

    with pg.connection(cfg) as conn:
        pt = latest_pt_card_import(conn, season=season)
        pt_ts = _iso_ts(pt.get("imported_at")) if pt else None
        box_ts = _latest_sync_finished_at(
            conn, ["boxscores", "boxscores-live", "boxscores-season"]
        )
        roster_ts = _latest_sync_finished_at(conn, ["rosters", "rosters+transactions"])
        savant = latest_savant_sync(conn)
        savant_ts = (
            _iso_ts(savant.get("finished_at"))
            if savant and savant.get("status") == "success"
            else None
        )
        thebatx_bat = _max_thebatx_imported_at(
            conn, season=season, slate_date=scoring_day, projection_role="batter"
        )
        thebatx_sp = _max_thebatx_imported_at(
            conn, season=season, slate_date=scoring_day, projection_role="sp"
        )
        rotowire_ts = _max_rotowire_imported_at(
            conn, season=season, slate_date=scoring_day
        )
        saved_roster_ts = _max_saved_roster_at(conn, season=season)
        h2h_pairs = _h2h_pair_count(conn, season=season)
        season_pp_ts = store.max_computed_at(conn, season=season)
        rolling_pp_ts = rolling_store.max_computed_at(conn, season=season)

    player_cards_parts = {
        "season": str(season),
        "pt_cards": pt_ts,
        "rosters": roster_ts,
        "season_pp": season_pp_ts,
        "rolling_pp": rolling_pp_ts,
    }
    roster_builder_parts = {
        **player_cards_parts,
        "boxscores": box_ts,
        "calendar_day": calendar_day,
        "scoring_day": scoring_day,
        "savant": savant_ts,
        "h2h_pairs": h2h_pairs,
        "thebatx_bat": thebatx_bat,
        "thebatx_sp": thebatx_sp,
        "rotowire": rotowire_ts,
        "saved_roster": saved_roster_ts,
    }

    return {
        "season": season,
        "calendar_day": calendar_day,
        "player_cards": _version_token(player_cards_parts),
        "roster_builder": _version_token(roster_builder_parts),
    }
