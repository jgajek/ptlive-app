"""Persisted roster lineups per slate."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from ptlive.roster.rules import ALL_SLOTS


def _normalize_assignments(raw: dict[str, Any]) -> dict[str, int]:
    out: dict[str, int] = {}
    for slot in ALL_SLOTS:
        val = raw.get(slot)
        if val is None:
            continue
        try:
            out[slot] = int(val)
        except (TypeError, ValueError):
            continue
    return out


def fetch_saved_roster(
    conn: Any,
    *,
    season: int,
    slate_date: date,
) -> dict[str, int] | None:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select assignments
                from public.saved_rosters
                where season = %s and slate_date = %s
                """,
                (season, slate_date),
            )
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return None
            raise
        row = cur.fetchone()
    if not row:
        return None
    data = row[0]
    if isinstance(data, str):
        data = json.loads(data)
    if not isinstance(data, dict):
        return None
    return _normalize_assignments(data)


def fetch_saved_roster_meta(
    conn: Any,
    *,
    season: int,
    slate_date: date,
) -> dict[str, Any] | None:
    metrics: Any = None
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select slate_date, saved_at, metrics
                from public.saved_rosters
                where season = %s and slate_date = %s
                """,
                (season, slate_date),
            )
            row = cur.fetchone()
            if not row:
                return None
            slate, saved_at, metrics = row
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return None
            if getattr(exc, "pgcode", None) != "42703":
                raise
            conn.rollback()
            cur.execute(
                """
                select slate_date, saved_at
                from public.saved_rosters
                where season = %s and slate_date = %s
                """,
                (season, slate_date),
            )
            row = cur.fetchone()
            if not row:
                return None
            slate, saved_at = row

    saved_iso = (
        saved_at.isoformat()
        if saved_at is not None and hasattr(saved_at, "isoformat")
        else str(saved_at) if saved_at else None
    )
    slate_iso = slate.isoformat() if hasattr(slate, "isoformat") else str(slate)
    out: dict[str, Any] = {"slate_date": slate_iso, "saved_at": saved_iso}
    if metrics is not None:
        if isinstance(metrics, str):
            metrics = json.loads(metrics)
        out["metrics"] = metrics
    return out


def upsert_saved_roster(
    conn: Any,
    *,
    season: int,
    slate_date: date,
    assignments: dict[str, int],
    metrics: dict[str, Any] | None = None,
) -> str:
    payload = {slot: assignments[slot] for slot in ALL_SLOTS if slot in assignments}
    metrics_json = json.dumps(metrics) if metrics is not None else None
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                insert into public.saved_rosters (
                  season, slate_date, assignments, metrics, saved_at
                )
                values (%s, %s, %s::jsonb, %s::jsonb, now())
                on conflict (season, slate_date) do update set
                  assignments = excluded.assignments,
                  metrics = excluded.metrics,
                  saved_at = excluded.saved_at
                returning saved_at
                """,
                (season, slate_date, json.dumps(payload), metrics_json),
            )
        except Exception as exc:
            if getattr(exc, "pgcode", None) != "42703":
                raise
            conn.rollback()
            cur.execute(
                """
                insert into public.saved_rosters (season, slate_date, assignments, saved_at)
                values (%s, %s, %s::jsonb, now())
                on conflict (season, slate_date) do update set
                  assignments = excluded.assignments,
                  saved_at = excluded.saved_at
                returning saved_at
                """,
                (season, slate_date, json.dumps(payload)),
            )
        row = cur.fetchone()
    conn.commit()
    saved_at = row[0] if row else None
    if saved_at is not None and hasattr(saved_at, "isoformat"):
        return saved_at.isoformat()
    return str(saved_at) if saved_at else ""
