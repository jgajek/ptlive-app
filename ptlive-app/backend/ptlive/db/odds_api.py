"""Postgres helpers for Odds API settings and stored props."""

from __future__ import annotations

import json
from datetime import date
from typing import Any
from uuid import UUID

SECRET_KEY_ODDS_API = "odds_api_key"


def mask_api_key(key: str | None) -> str | None:
    if not key:
        return None
    k = key.strip()
    if len(k) <= 4:
        return "****"
    return f"{'*' * (len(k) - 4)}{k[-4:]}"


def get_stored_api_key(conn: Any) -> str | None:
    with conn.cursor() as cur:
        try:
            cur.execute(
                "select value from public.integration_secrets where key = %s",
                (SECRET_KEY_ODDS_API,),
            )
            row = cur.fetchone()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return None
            raise
    if not row:
        return None
    val = (row[0] or "").strip()
    return val or None


def set_stored_api_key(conn: Any, api_key: str) -> None:
    key = api_key.strip()
    if not key:
        raise ValueError("API key cannot be empty.")
    with conn.cursor() as cur:
        cur.execute(
            """
            insert into public.integration_secrets (key, value, updated_at)
            values (%s, %s, now())
            on conflict (key) do update set
              value = excluded.value,
              updated_at = now()
            """,
            (SECRET_KEY_ODDS_API, key),
        )


def clear_stored_api_key(conn: Any) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "delete from public.integration_secrets where key = %s",
            (SECRET_KEY_ODDS_API,),
        )


def start_fetch_run(conn: Any, *, prop_date: date) -> UUID:
    with conn.cursor() as cur:
        cur.execute(
            """
            insert into public.integration_sync_runs (
              source, sync_kind, season, status, metadata
            )
            values ('odds_api', 'daily_props', null, 'running', %s::jsonb)
            returning id
            """,
            (json.dumps({"prop_date": prop_date.isoformat()}),),
        )
        run_id = cur.fetchone()[0]
    return UUID(str(run_id))


def finish_fetch_run(
    conn: Any,
    *,
    run_id: UUID,
    status: str,
    metadata: dict[str, Any],
    error_message: str | None = None,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            update public.integration_sync_runs
            set finished_at = now(),
                status = %s,
                error_message = %s,
                metadata = %s::jsonb
            where id = %s
            """,
            (status, error_message, json.dumps(metadata), str(run_id)),
        )


def replace_props_for_date(
    conn: Any,
    *,
    run_id: UUID,
    prop_date: date,
    rows: list[dict[str, Any]],
) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "delete from public.odds_api_player_props where prop_date = %s",
            (prop_date,),
        )
        if not rows:
            return 0
        cur.executemany(
            """
            insert into public.odds_api_player_props (
              fetch_run_id, prop_date, player_name, event_id,
              home_team, away_team, role, lines,
              has_required_markets, missing_markets
            )
            values (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s::jsonb)
            """,
            [
                (
                    str(run_id),
                    prop_date,
                    r["player_name"],
                    r["event_id"],
                    r.get("home_team"),
                    r.get("away_team"),
                    r["role"],
                    json.dumps(r["lines"]),
                    bool(r.get("has_required_markets")),
                    json.dumps(r.get("missing_markets") or []),
                )
                for r in rows
            ],
        )
    return len(rows)


def team_ids_by_name(conn: Any) -> dict[str, int]:
    with conn.cursor() as cur:
        try:
            cur.execute(
                "select name, mlb_team_id from public.teams where name is not null"
            )
            rows = cur.fetchall()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {}
            raise
    return {str(name): int(tid) for name, tid in rows if name and tid is not None}


def replace_game_lines_for_date(
    conn: Any,
    *,
    run_id: UUID,
    prop_date: date,
    rows: list[dict[str, Any]],
) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "delete from public.odds_api_game_lines where prop_date = %s",
            (prop_date,),
        )
        if not rows:
            return 0
        cur.executemany(
            """
            insert into public.odds_api_game_lines (
              fetch_run_id, prop_date, event_id,
              home_team, away_team, home_mlb_team_id, away_mlb_team_id,
              commence_time, total_line, p_over,
              p_home_win, p_away_win, home_spread, away_spread,
              books
            )
            values (
              %s, %s, %s, %s, %s, %s, %s, %s::timestamptz, %s, %s,
              %s, %s, %s, %s, %s::jsonb
            )
            """,
            [
                (
                    str(run_id),
                    prop_date,
                    r["event_id"],
                    r["home_team"],
                    r["away_team"],
                    r.get("home_mlb_team_id"),
                    r.get("away_mlb_team_id"),
                    r.get("commence_time"),
                    r["total_line"],
                    r.get("p_over"),
                    r.get("p_home_win"),
                    r.get("p_away_win"),
                    r.get("home_spread"),
                    r.get("away_spread"),
                    json.dumps(r.get("books") or []),
                )
                for r in rows
            ],
        )
    return len(rows)


def game_lines_summary_for_date(conn: Any, prop_date: date) -> dict[str, Any]:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select
                  count(*) as games,
                  round(avg(total_line)::numeric, 1) as avg_total_line,
                  round(max(total_line)::numeric, 1) as max_total_line,
                  round(min(total_line)::numeric, 1) as min_total_line
                from public.odds_api_game_lines
                where prop_date = %s
                """,
                (prop_date,),
            )
            row = cur.fetchone()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {
                    "games": 0,
                    "avg_total_line": None,
                    "max_total_line": None,
                    "min_total_line": None,
                }
            raise
    if not row:
        return {
            "games": 0,
            "avg_total_line": None,
            "max_total_line": None,
            "min_total_line": None,
        }
    cols = [d[0] for d in cur.description]
    out = dict(zip(cols, row, strict=True))
    for k in ("avg_total_line", "max_total_line", "min_total_line"):
        if out.get(k) is not None:
            out[k] = float(out[k])
    out["games"] = int(out.get("games") or 0)
    return out


def latest_odds_run(conn: Any) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select id, sync_kind, started_at, finished_at, status,
                       error_message, metadata
                from public.integration_sync_runs
                where source = 'odds_api'
                order by started_at desc
                limit 1
                """
            )
            row = cur.fetchone()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return None
            raise
    if not row:
        return None
    cols = [d[0] for d in cur.description]
    out = dict(zip(cols, row, strict=True))
    for k in ("started_at", "finished_at"):
        if out.get(k) is not None and hasattr(out[k], "isoformat"):
            out[k] = out[k].isoformat()
    if out.get("id") is not None:
        out["id"] = str(out["id"])
    meta = out.get("metadata")
    if meta and not isinstance(meta, dict):
        out["metadata"] = json.loads(meta) if meta else None
    return out


def props_summary_for_date(conn: Any, prop_date: date) -> dict[str, int]:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select
                  count(*) as total_rows,
                  count(*) filter (where role = 'batter') as batters,
                  count(*) filter (where role = 'batter' and has_required_markets) as batters_full,
                  count(*) filter (where role = 'SP') as sp,
                  count(*) filter (where role = 'SP' and has_required_markets) as sp_full,
                  count(*) filter (where role = 'RP') as rp
                from public.odds_api_player_props
                where prop_date = %s
                """,
                (prop_date,),
            )
            row = cur.fetchone()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {
                    "total_rows": 0,
                    "batters": 0,
                    "batters_full": 0,
                    "sp": 0,
                    "sp_full": 0,
                    "rp": 0,
                }
            raise
    if not row:
        return {
            "total_rows": 0,
            "batters": 0,
            "batters_full": 0,
            "sp": 0,
            "sp_full": 0,
            "rp": 0,
        }
    cols = [d[0] for d in cur.description]
    return dict(zip(cols, row, strict=True))
