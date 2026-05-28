"""Read integration sync status and Hub inventory."""

from __future__ import annotations

from datetime import date
from typing import Any

from ptlive.api.mlb_sync_jobs import MLB_JOBS
from ptlive.config import AppConfig
from ptlive.db import crosswalk as crosswalk_db
from ptlive.db import pg

MLB_INTEGRATION = {
    "id": "mlb_hub",
    "name": "MLB Stats API → Hub (Postgres)",
    "description": "Teams, rosters, transactions, and standard season stat lines (same data as Savant player Standard tab).",
    "schedule_hint": "make sync",
    "docs_url": "https://statsapi.mlb.com",
}

PT_CARDS_INTEGRATION = {
    "id": "pt_cards",
    "name": "PT Live card database",
    "description": "OOTP pt_card_list.csv — link to MLBAM via Chadwick crosswalk on brefid.",
    "schedule_hint": "Upload card list, then Refresh crosswalk (after Hub sync for manual matches)",
}

ODDS_API_INTEGRATION = {
    "id": "odds_api",
    "name": "The Odds API",
    "description": "MLB player prop lines for today's slate (raw O/U by market, stored for roster optimization).",
    "schedule_hint": "Manual fetch before lineup lock; each event costs credits (markets × regions).",
    "docs_url": "https://the-odds-api.com/liveapi/guides/v4/",
}

SAVANT_INTEGRATION = {
    "id": "savant",
    "name": "Baseball Savant (Statcast)",
    "description": "Season Statcast leaderboards per player and team — exit velo, barrels, xwOBA/xERA, team expected offense/defense (MLBAM id).",
    "schedule_hint": "make sync-savant-daily (nightly) or Sync → Fetch now",
    "docs_url": "https://baseballsavant.mlb.com",
}

THE_BATX_INTEGRATION = {
    "id": "thebatx",
    "name": "THE BAT X projections",
    "description": "Daily hitter and SP projection CSV exports — stored per slate with full import history for training and evaluation.",
    "schedule_hint": "Upload hitter + starter CSVs; Refresh crosswalk (PT cards) also maps PLAYERID → MLBAM",
}

ROTOWIRE_INTEGRATION = {
    "id": "rotowire",
    "name": "RotoWire projections",
    "description": "Daily mlb-daily-projections-All.csv — matched to PT Live cards by name and franchise, PP scored for roster optimizer.",
    "schedule_hint": "Upload daily CSV on Sync; re-import replaces the active slate rowset",
}


def _serialize_run(row: dict[str, Any]) -> dict[str, Any]:
    for k in ("started_at", "finished_at", "watermark_date"):
        if row.get(k) is not None and hasattr(row[k], "isoformat"):
            row[k] = row[k].isoformat()
    if row.get("metadata") and not isinstance(row["metadata"], dict):
        import json

        row["metadata"] = json.loads(row["metadata"]) if row["metadata"] else None
    if row.get("id") is not None:
        row["id"] = str(row["id"])
    return row


_HUB_RUN_COLS = """
    id, sync_kind, started_at, finished_at, status,
    rows_teams, rows_players, rows_roster, rows_transactions,
    rows_games, rows_boxscores, rows_player_lines,
    error_message, watermark_date
"""


def latest_hub_sync(conn: Any) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            select {_HUB_RUN_COLS}
            from sync_runs
            order by started_at desc
            limit 1
            """
        )
        row = cur.fetchone()
        if not row:
            return None
        cols = [d[0] for d in cur.description]
        return _serialize_run(dict(zip(cols, row, strict=True)))


def latest_hub_runs_by_kind(conn: Any) -> dict[str, dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            f"""
            select distinct on (sync_kind) {_HUB_RUN_COLS}
            from sync_runs
            order by sync_kind, started_at desc
            """
        )
        cols = [d[0] for d in cur.description]
        out: dict[str, dict[str, Any]] = {}
        for row in cur.fetchall():
            run = _serialize_run(dict(zip(cols, row, strict=True)))
            kind = run.get("sync_kind")
            if kind:
                out[str(kind)] = run
        return out


def _safe_count(conn: Any, cur: Any, sql: str, params: tuple[Any, ...] = ()) -> int:
    try:
        cur.execute(sql, params)
        return int(cur.fetchone()[0])
    except Exception as exc:
        # Boxscore tables may be missing if migrations have not been applied yet.
        if getattr(exc, "pgcode", None) in ("42P01", "42703"):
            conn.rollback()
            return 0
        raise


def hub_inventory(conn: Any, *, season: int) -> dict[str, int]:
    with conn.cursor() as cur:
        teams = _safe_count(conn, cur, "select count(*) from teams where season = %s", (season,))
        players = _safe_count(conn, cur, "select count(*) from players")
        roster_rows = _safe_count(conn, cur, "select count(*) from player_roster_status")
        transactions = _safe_count(conn, cur, "select count(*) from transactions")
        games = _safe_count(
            conn, cur, "select count(*) from games where season = %s", (season,)
        )
        # Full JSON boxscores table was dropped; count games with a fetched boxscore.
        boxscores = _safe_count(
            conn,
            cur,
            """
            select count(*) from games
            where season = %s and boxscore_fetched_at is not null
            """,
            (season,),
        )
        player_lines = _safe_count(
            conn,
            cur,
            "select count(*) from player_game_lines where season = %s",
            (season,),
        )
        standard_stat_rows = _safe_count(
            conn,
            cur,
            "select count(*) from player_season_standard_stats where season = %s",
            (season,),
        )
    return {
        "teams": teams,
        "players": players,
        "roster_rows": roster_rows,
        "transactions": transactions,
        "games": games,
        "boxscores": boxscores,
        "player_game_lines": player_lines,
        "standard_stat_rows": standard_stat_rows,
    }


def _pick_latest_run(
    runs_by_kind: dict[str, dict[str, Any]], sync_kinds: list[str]
) -> dict[str, Any] | None:
    best: dict[str, Any] | None = None
    best_started: str | None = None
    for kind in sync_kinds:
        run = runs_by_kind.get(kind)
        if not run:
            continue
        started = run.get("started_at") or ""
        if best is None or started > (best_started or ""):
            best = run
            best_started = started
    return best


def mlb_fetch_types_payload(
    runs_by_kind: dict[str, dict[str, Any]],
    inventory: dict[str, int],
) -> list[dict[str, Any]]:
    hub_keys_by_job: dict[str, list[str]] = {
        "hub_full": ["teams", "players", "roster_rows", "transactions", "standard_stat_rows"],
        "boxscores_live": ["games", "boxscores", "player_game_lines"],
        "boxscores_today": ["games", "boxscores", "player_game_lines"],
        "boxscores_season": ["games", "boxscores", "player_game_lines"],
    }
    out: list[dict[str, Any]] = []
    for job_id, meta in MLB_JOBS.items():
        last = _pick_latest_run(runs_by_kind, meta["sync_kinds"])
        last_success = None
        if last and last.get("status") == "success":
            last_success = last.get("finished_at")
        out.append(
            {
                "id": job_id,
                "label": meta["label"],
                "description": meta["description"],
                "sync_kinds": meta["sync_kinds"],
                "cli_hint": meta["cli_hint"],
                "slow": meta.get("slow", False),
                "hub_counts": {
                    k: inventory.get(k, 0) for k in hub_keys_by_job.get(job_id, [])
                },
                "last_run": last,
                "last_success_at": last_success,
                "last_status": last.get("status") if last else None,
            }
        )
    return out


def latest_savant_sync(conn: Any) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            select id, sync_kind, season, started_at, finished_at, status,
                   rows_batting, rows_pitching, error_message, metadata
            from integration_sync_runs
            where source = 'savant'
            order by started_at desc
            limit 1
            """
        )
        row = cur.fetchone()
        if not row:
            return None
        cols = [d[0] for d in cur.description]
        return _serialize_run(dict(zip(cols, row, strict=True)))


def recent_savant_runs(conn: Any, *, limit: int = 10) -> list[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select id, sync_kind, season, started_at, finished_at, status,
                   rows_batting, rows_pitching, error_message
            from integration_sync_runs
            where source = 'savant'
            order by started_at desc
            limit %s
            """,
            (limit,),
        )
        cols = [d[0] for d in cur.description]
        return [_serialize_run(dict(zip(cols, r, strict=True))) for r in cur.fetchall()]


def savant_player_stats_summary(conn: Any, *, season: int) -> dict[str, Any]:
    from ptlive.sync.savant_sync import savant_summary

    try:
        return savant_summary(conn, season=season)
    except Exception as exc:
        if getattr(exc, "pgcode", None) == "42P01":
            conn.rollback()
            return {"season": season, "by_role": {}, "distinct_players": 0, "table_missing": True}
        raise


def latest_pt_card_import(conn: Any, *, season: int) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            select id, season, source_path, file_checksum, source_mtime,
                   cards_seen, cards_added, cards_updated, cards_unchanged, imported_at
            from pt_card_imports
            where season = %s
            order by imported_at desc
            limit 1
            """,
            (season,),
        )
        row = cur.fetchone()
        if not row:
            return None
        cols = [d[0] for d in cur.description]
        out = dict(zip(cols, row, strict=True))
        for k in ("imported_at", "source_mtime"):
            if out.get(k) is not None and hasattr(out[k], "isoformat"):
                out[k] = out[k].isoformat()
        if out.get("id") is not None:
            out["id"] = str(out["id"])
        return out


def pt_card_summary(conn: Any, *, season: int) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            "select count(*) from pt_cards where season = %s",
            (season,),
        )
        total = int(cur.fetchone()[0])
        cur.execute(
            """
            select tier, count(*) from pt_cards
            where season = %s
            group by tier
            order by tier
            """,
            (season,),
        )
        by_tier = {str(tier): int(n) for tier, n in cur.fetchall()}
        cur.execute(
            """
            select count(*) from pt_cards c
            where c.season = %s
              and c.brefid is not null
              and exists (
                select 1 from player_id_crosswalk x where x.brefid = c.brefid
              )
            """,
            (season,),
        )
        with_mlbam = int(cur.fetchone()[0])
        cur.execute(
            """
            select count(*) from pt_cards
            where season = %s and is_two_way
            """,
            (season,),
        )
        two_way = int(cur.fetchone()[0])
        cur.execute(
            """
            select max(source_export_date) from pt_cards where season = %s
            """,
            (season,),
        )
        latest_export = cur.fetchone()[0]
    export_str = None
    if latest_export is not None:
        export_str = (
            latest_export.isoformat()
            if hasattr(latest_export, "isoformat")
            else str(latest_export)
        )
    return {
        "total_cards": total,
        "by_tier": by_tier,
        "with_mlbam_id": with_mlbam,
        "two_way": two_way,
        "latest_export_date": export_str,
    }


def crosswalk_status(conn: Any, *, season: int) -> dict[str, Any]:
    try:
        return crosswalk_db.crosswalk_summary(conn, season=season)
    except Exception as exc:
        if getattr(exc, "pgcode", None) == "42P01":
            conn.rollback()
            return {
                "chadwick_rows": 0,
                "manual_rows": 0,
                "last_refreshed_at": None,
                "cards_with_brefid": 0,
                "cards_linked": 0,
                "brefs_missing_crosswalk": 0,
                "table_missing": True,
            }
        raise


def _serialize_import_row(row: dict[str, Any]) -> dict[str, Any]:
    for k in ("imported_at", "superseded_at", "slate_date"):
        if row.get(k) is not None and hasattr(row[k], "isoformat"):
            row[k] = row[k].isoformat()
    if row.get("id") is not None:
        row["id"] = str(row["id"])
    if row.get("superseded_by") is not None:
        row["superseded_by"] = str(row["superseded_by"])
    if row.get("schedule_id") is not None:
        row["schedule_id"] = int(row["schedule_id"])
    return row


def latest_thebatx_imports(conn: Any, *, season: int, limit: int = 8) -> list[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select id, season, projection_role, slate_date, slate_key, schedule_id,
                   source_path, file_checksum, rows_imported, imported_at, superseded_at
            from thebatx_imports
            where season = %s
            order by imported_at desc
            limit %s
            """,
            (season, limit),
        )
        cols = [d[0] for d in cur.description]
        return [_serialize_import_row(dict(zip(cols, r, strict=True))) for r in cur.fetchall()]


def _serialize_rotowire_import_row(row: dict[str, Any]) -> dict[str, Any]:
    for k in ("imported_at", "superseded_at", "slate_date"):
        if row.get(k) is not None and hasattr(row[k], "isoformat"):
            row[k] = row[k].isoformat()
    if row.get("id") is not None:
        row["id"] = str(row["id"])
    if row.get("superseded_by") is not None:
        row["superseded_by"] = str(row["superseded_by"])
    return row


def latest_rotowire_imports(conn: Any, *, season: int, limit: int = 8) -> list[dict[str, Any]]:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select id, season, slate_date, source_path, file_checksum,
                       rows_imported, rows_matched, imported_at, superseded_at
                from rotowire_imports
                where season = %s
                order by imported_at desc
                limit %s
                """,
                (season, limit),
            )
            cols = [d[0] for d in cur.description]
            return [
                _serialize_rotowire_import_row(dict(zip(cols, r, strict=True)))
                for r in cur.fetchall()
            ]
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return []
            raise


def rotowire_summary(conn: Any, *, season: int) -> dict[str, Any]:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select count(*) filter (where superseded_at is null),
                       count(*) filter (where superseded_at is not null),
                       coalesce(sum(rows_imported) filter (where superseded_at is null), 0),
                       coalesce(sum(rows_matched) filter (where superseded_at is null), 0)
                from rotowire_imports
                where season = %s
                """,
                (season,),
            )
            active_n, hist_n, active_rows, active_matched = cur.fetchone()
            cur.execute(
                "select count(distinct slate_date) from rotowire_imports where season = %s",
                (season,),
            )
            slate_days = int(cur.fetchone()[0])
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {"table_missing": True}
            raise
    return {
        "active_imports": int(active_n),
        "active_rows": int(active_rows),
        "active_matched": int(active_matched),
        "historical_imports": int(hist_n),
        "slate_days": slate_days,
    }


def thebatx_summary(conn: Any, *, season: int) -> dict[str, Any]:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select projection_role, count(*) filter (where superseded_at is null),
                       count(*) filter (where superseded_at is not null),
                       coalesce(sum(rows_imported) filter (where superseded_at is null), 0)
                from thebatx_imports
                where season = %s
                group by projection_role
                """,
                (season,),
            )
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {"table_missing": True, "active": {}, "historical_imports": 0}
            raise
        active: dict[str, Any] = {}
        historical = 0
        for role, active_n, hist_n, active_rows in cur.fetchall():
            active[str(role)] = {
                "active_imports": int(active_n),
                "active_rows": int(active_rows),
            }
            historical += int(hist_n)
        cur.execute(
            "select count(distinct slate_date) from thebatx_imports where season = %s",
            (season,),
        )
        slate_days = int(cur.fetchone()[0])
    return {
        "active": active,
        "historical_imports": historical,
        "slate_days": slate_days,
    }


def odds_api_status(conn: Any, *, prop_date: date) -> dict[str, Any]:
    from ptlive.db import odds_api as odds_db
    from ptlive.roster.daily_pp import scoring_day_et
    from ptlive.sync.odds_api_sync import active_api_key_source

    day = prop_date or scoring_day_et()
    stored_key = odds_db.get_stored_api_key(conn)
    env_key = __import__("os").environ.get("ODDS_API_KEY", "").strip() or None
    active_source = active_api_key_source(stored_key=stored_key, env_key=env_key)
    effective = stored_key or env_key
    last_run = odds_db.latest_odds_run(conn)
    summary = odds_db.props_summary_for_date(conn, day)
    game_lines = odds_db.game_lines_summary_for_date(conn, day)
    meta = (last_run or {}).get("metadata") or {}
    return {
        "has_api_key": bool(effective),
        "api_key_masked": odds_db.mask_api_key(effective),
        "api_key_source": active_source,
        "has_stored_key": bool(stored_key),
        "has_env_key": bool(env_key),
        "stored_key_masked": odds_db.mask_api_key(stored_key),
        "env_overridden_by_stored": bool(stored_key and env_key),
        "prop_date": day.isoformat(),
        "props_summary": summary,
        "game_lines_summary": game_lines,
        "credits_remaining": meta.get("credits_remaining"),
        "credits_used": meta.get("credits_used"),
        "last_run": last_run,
        "last_success_at": (
            last_run.get("finished_at")
            if last_run and last_run.get("status") == "success"
            else None
        ),
        "last_status": last_run.get("status") if last_run else None,
    }


def get_sync_status(cfg: AppConfig) -> dict[str, Any]:
    from ptlive.roster.daily_pp import scoring_day_et

    with pg.connection(cfg) as conn:
        pg.fail_stale_sync_runs(conn)
        hub_run = latest_hub_sync(conn)
        hub_runs_by_kind = latest_hub_runs_by_kind(conn)
        hub_inventory_counts = hub_inventory(conn, season=cfg.mlb_season)
        mlb_fetch_types = mlb_fetch_types_payload(hub_runs_by_kind, hub_inventory_counts)
        pt_import = latest_pt_card_import(conn, season=cfg.mlb_season)
        pt_stats = pt_card_summary(conn, season=cfg.mlb_season)
        pt_crosswalk = crosswalk_status(conn, season=cfg.mlb_season)
        savant_run = latest_savant_sync(conn)
        savant_recent = recent_savant_runs(conn)
        savant_stats = savant_player_stats_summary(conn, season=cfg.mlb_season)
        odds_status = odds_api_status(conn, prop_date=scoring_day_et())
        thebatx_recent = latest_thebatx_imports(conn, season=cfg.mlb_season)
        thebatx_stats = thebatx_summary(conn, season=cfg.mlb_season)
        thebatx_last = thebatx_recent[0] if thebatx_recent else None
        rotowire_recent = latest_rotowire_imports(conn, season=cfg.mlb_season)
        rotowire_stats = rotowire_summary(conn, season=cfg.mlb_season)
        rotowire_last = rotowire_recent[0] if rotowire_recent else None
        from ptlive.db import thebatx_crosswalk as thebatx_xw_db

        thebatx_xw = thebatx_xw_db.thebatx_crosswalk_summary(conn)
        if thebatx_stats and not thebatx_stats.get("table_missing"):
            thebatx_stats["crosswalk"] = thebatx_xw

    integrations = [
        {
            **MLB_INTEGRATION,
            "last_run": hub_run,
            "last_success_at": hub_run["finished_at"] if hub_run and hub_run.get("status") == "success" else None,
            "last_status": hub_run.get("status") if hub_run else None,
            "hub_inventory": hub_inventory_counts,
            "fetch_types": mlb_fetch_types,
        },
        {
            **PT_CARDS_INTEGRATION,
            "last_run": pt_import,
            "last_success_at": pt_import["imported_at"] if pt_import else None,
            "last_status": "success" if pt_import else None,
            "card_stats": pt_stats,
            "last_import": pt_import,
            "crosswalk": pt_crosswalk,
        },
        {
            **ODDS_API_INTEGRATION,
            "last_run": odds_status.get("last_run"),
            "last_success_at": odds_status.get("last_success_at"),
            "last_status": odds_status.get("last_status"),
            "odds_api": odds_status,
        },
        {
            **SAVANT_INTEGRATION,
            "last_run": savant_run,
            "last_success_at": (
                savant_run.get("finished_at")
                if savant_run and savant_run.get("status") == "success"
                else None
            ),
            "last_status": savant_run.get("status") if savant_run else None,
            "categories": ["statcast", "expected", "percentile", "team_expected"],
            "recent_runs": savant_recent,
            "savant_stats": savant_stats,
        },
        {
            **THE_BATX_INTEGRATION,
            "last_run": thebatx_last,
            "last_success_at": (
                thebatx_last.get("imported_at")
                if thebatx_last and thebatx_last.get("superseded_at") is None
                else None
            ),
            "last_status": "success" if thebatx_last else None,
            "thebatx_stats": thebatx_stats,
            "recent_imports": thebatx_recent,
        },
        {
            **ROTOWIRE_INTEGRATION,
            "last_run": rotowire_last,
            "last_success_at": (
                rotowire_last.get("imported_at")
                if rotowire_last and rotowire_last.get("superseded_at") is None
                else None
            ),
            "last_status": "success" if rotowire_last else None,
            "rotowire_stats": rotowire_stats,
            "rotowire_recent_imports": rotowire_recent,
        },
    ]
    return {"season": cfg.mlb_season, "integrations": integrations}


def get_run(cfg: AppConfig, run_id: str) -> dict[str, Any] | None:
    with pg.connection(cfg) as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                select {_HUB_RUN_COLS}
                from sync_runs
                where id = %s
                """,
                (run_id,),
            )
            row = cur.fetchone()
            if row:
                cols = [d[0] for d in cur.description]
                return _serialize_run(dict(zip(cols, row, strict=True)))
            cur.execute(
                """
                select id, source, sync_kind, season, started_at, finished_at, status,
                       rows_teams, rows_batting, rows_pitching, rows_fielding,
                       error_message, metadata
                from integration_sync_runs
                where id = %s
                """,
                (run_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            cols = [d[0] for d in cur.description]
            return _serialize_run(dict(zip(cols, row, strict=True)))
