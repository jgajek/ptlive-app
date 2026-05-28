"""Attach THE BAT X daily hitter E[PP] to roster builder cards."""

from __future__ import annotations

from datetime import date
from typing import Any

from ptlive.roster.daily_pp import scoring_day_et
from ptlive.thebatx.batter_pp import thebatx_batter_expected_pp
from ptlive.thebatx.sp_pp import thebatx_sp_expected_pp


def _pick_best_projection(
    candidates: list[dict[str, Any]],
    *,
    mlb_team_abbr: str | None,
) -> dict[str, Any] | None:
    if not candidates:
        return None

    card_team = (mlb_team_abbr or "").strip().upper()

    def sort_key(row: dict[str, Any]) -> tuple:
        ipl = 0 if row.get("in_projected_lineup") else 1
        team = (row.get("team_abbr") or "").strip().upper()
        team_match = 0 if card_team and team and team == card_team else 1
        sk = (row.get("slate_key") or "").strip()
        if sk == "Main":
            slate_pri = 0
        elif sk == "--":
            slate_pri = 1
        else:
            slate_pri = 2
        fpts = float(row.get("fpts") or 0)
        return (ipl, team_match, slate_pri, -fpts)

    return min(candidates, key=sort_key)


def fetch_hitter_projections_by_mlbam(
    conn: Any,
    *,
    season: int,
    slate_date: date,
    mlbam_ids: list[int],
) -> dict[int, list[dict[str, Any]]]:
    if not mlbam_ids:
        return {}
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select
                  x.mlbam_id,
                  p.thebat_player_id,
                  p.in_projected_lineup,
                  p.team_abbr,
                  p.opp_team_abbr,
                  p.fpts,
                  p.pa,
                  p.ab,
                  p.h,
                  p.hr,
                  p.r,
                  p.rbi,
                  p.sb,
                  p.bb,
                  p.raw,
                  i.slate_key
                from public.thebatx_player_crosswalk x
                join public.thebatx_active_hitter_projections p
                  on p.thebat_player_id = x.thebat_player_id
                join public.thebatx_active_imports i on i.id = p.import_id
                where i.season = %s
                  and i.slate_date = %s
                  and x.mlbam_id = any(%s)
                """,
                (season, slate_date, mlbam_ids),
            )
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {}
            raise

    grouped: dict[int, list[dict[str, Any]]] = {}
    for row in rows:
        mid = row.get("mlbam_id")
        if mid is None:
            continue
        grouped.setdefault(int(mid), []).append(row)
    return grouped


def fetch_sp_projections_by_mlbam(
    conn: Any,
    *,
    season: int,
    slate_date: date,
    mlbam_ids: list[int],
) -> dict[int, list[dict[str, Any]]]:
    if not mlbam_ids:
        return {}
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select
                  x.mlbam_id,
                  p.thebat_player_id,
                  p.team_abbr,
                  p.opp_team_abbr,
                  p.fpts,
                  p.ip,
                  p.outs,
                  p.k,
                  p.bb,
                  p.er,
                  p.w,
                  p.qs,
                  p.cg,
                  p.raw,
                  i.slate_key,
                  i.schedule_id
                from public.thebatx_player_crosswalk x
                join public.thebatx_active_sp_projections p
                  on p.thebat_player_id = x.thebat_player_id
                join public.thebatx_active_imports i on i.id = p.import_id
                where i.season = %s
                  and i.slate_date = %s
                  and x.mlbam_id = any(%s)
                """,
                (season, slate_date, mlbam_ids),
            )
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return {}
            raise

    grouped: dict[int, list[dict[str, Any]]] = {}
    for row in rows:
        mid = row.get("mlbam_id")
        if mid is None:
            continue
        grouped.setdefault(int(mid), []).append(row)
    return grouped


def _pick_best_sp_projection(
    candidates: list[dict[str, Any]],
    *,
    mlb_team_abbr: str | None,
) -> dict[str, Any] | None:
    if not candidates:
        return None
    card_team = (mlb_team_abbr or "").strip().upper()

    def sort_key(row: dict[str, Any]) -> tuple:
        team = (row.get("team_abbr") or "").strip().upper()
        team_match = 0 if card_team and team and team == card_team else 1
        sk = (row.get("slate_key") or "").strip()
        if sk == "Main":
            slate_pri = 0
        elif sk == "--":
            slate_pri = 1
        else:
            slate_pri = 2
        fpts = float(row.get("fpts") or 0)
        return (team_match, slate_pri, -fpts)

    return min(candidates, key=sort_key)


def attach_thebatx_sp_pp(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
    slate_date: date | None = None,
) -> dict[str, Any]:
    """Set ``thebatx_sp_pp`` on cards with a crosswalked SP projection."""
    day = slate_date or scoring_day_et()
    pitcher_cards = [
        c
        for c in cards
        if str(c.get("position_code") or "") == "1"
        or (c.get("pitcher_subtype") or "").strip().upper() == "SP"
        or c.get("is_two_way")
    ]
    mlbam_ids = sorted(
        {int(c["mlbam_id"]) for c in pitcher_cards if c.get("mlbam_id") is not None}
    )
    grouped = fetch_sp_projections_by_mlbam(
        conn, season=season, slate_date=day, mlbam_ids=mlbam_ids
    )

    attached = 0
    for card in cards:
        card["thebatx_sp_pp"] = None
        card["thebatx_sp_k10_bonus_pp"] = None

        mlbam = card.get("mlbam_id")
        if mlbam is None:
            continue
        candidates = grouped.get(int(mlbam))
        if not candidates:
            continue
        pick = _pick_best_sp_projection(
            candidates,
            mlb_team_abbr=card.get("mlb_team_abbr"),
        )
        if not pick:
            continue

        ev = thebatx_sp_expected_pp(pick)
        card["thebatx_sp_pp"] = ev["total_pp"]
        card["thebatx_sp_k10_bonus_pp"] = ev.get("k_bonus_10plus_pp")
        card["thebatx_sp_fpts"] = (
            round(float(pick["fpts"]), 2) if pick.get("fpts") is not None else None
        )
        card["thebatx_sp_team_abbr"] = pick.get("team_abbr")
        card["thebatx_sp_opp_abbr"] = pick.get("opp_team_abbr")
        attached += 1

    return {
        "slate_date": day.isoformat(),
        "season": season,
        "projections_available": bool(grouped),
        "mapped_starters": attached,
        "crosswalk_pool": len(mlbam_ids),
    }


def attach_thebatx_batter_pp(
    conn: Any,
    cards: list[dict[str, Any]],
    *,
    season: int,
    slate_date: date | None = None,
) -> dict[str, Any]:
    """
    Set ``thebatx_pp`` and related fields on each card with a crosswalked hitter projection.
    """
    day = slate_date or scoring_day_et()
    mlbam_ids = sorted(
        {int(c["mlbam_id"]) for c in cards if c.get("mlbam_id") is not None}
    )
    grouped = fetch_hitter_projections_by_mlbam(
        conn, season=season, slate_date=day, mlbam_ids=mlbam_ids
    )

    attached = 0
    in_lineup = 0
    for card in cards:
        card["thebatx_pp"] = None
        card["thebatx_in_lineup"] = None
        card["thebatx_fpts"] = None
        card["thebatx_hits_bonus_pp"] = None
        card.setdefault("thebatx_sp_pp", None)
        card["thebatx_slate_date"] = day.isoformat()

        mlbam = card.get("mlbam_id")
        if mlbam is None:
            continue
        candidates = grouped.get(int(mlbam))
        pick = _pick_best_projection(
            candidates or [],
            mlb_team_abbr=card.get("mlb_team_abbr"),
        )
        if not pick:
            continue

        ev = thebatx_batter_expected_pp(pick)
        card["thebatx_pp"] = ev["total_pp"]
        card["thebatx_in_lineup"] = bool(pick.get("in_projected_lineup"))
        card["thebatx_fpts"] = (
            round(float(pick["fpts"]), 2) if pick.get("fpts") is not None else None
        )
        card["thebatx_hits_bonus_pp"] = ev.get("hits_bonus_4plus_pp")
        card["thebatx_team_abbr"] = pick.get("team_abbr")
        card["thebatx_opp_abbr"] = pick.get("opp_team_abbr")
        attached += 1
        if card["thebatx_in_lineup"]:
            in_lineup += 1

    return {
        "slate_date": day.isoformat(),
        "season": season,
        "projections_available": bool(grouped),
        "mapped_hitters": attached,
        "in_projected_lineup": in_lineup,
        "crosswalk_pool": len(mlbam_ids),
    }
