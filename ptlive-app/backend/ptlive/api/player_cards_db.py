"""Postgres reads for PT Live player card browse and detail."""

from __future__ import annotations

from typing import Any

from ptlive.api.player_live_team import LIVE_MLB_TEAM_ID_EXPR, LIVE_TEAM_LATERAL_JOIN
from ptlive.api.player_pp_history import build_player_pp_performance
from ptlive.api.roster_builder_db import fetch_builder_cards
from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.roster.daily_pp import scoring_day_et, today_et


_CARD_SELECT = """
select
  c.card_id,
  c.brefid,
  x.mlbam_id,
  coalesce(p.full_name, trim(concat(c.first_name, ' ', c.last_name))) as player_name,
  p.bat_side,
  p.pitch_hand,
  p.birth_date,
  p.height,
  p.weight_pounds,
  p.primary_position_abbr,
  c.card_value,
  c.tier,
  c.tier_export,
  c.position_code,
  c.position_label,
  c.pitcher_subtype,
  c.is_two_way,
  c.franchise,
  c.team_name as ootp_team_name,
  c.card_title,
  c.source_export_date,
  {live_team_id} as mlb_team_id,
  tm.abbreviation as mlb_team_abbr,
  tm.name as mlb_team_name,
  r.roster_status_code,
  r.roster_status_description,
  r.injury_note,
  r.is_on_injured_list,
  r.is_on_active_roster
from public.pt_cards c
left join public.player_id_crosswalk x on x.brefid = c.brefid
left join public.players p on p.mlbam_id = x.mlbam_id
left join public.player_roster_status r on r.mlbam_id = x.mlbam_id
{_live_team_lateral}
left join public.teams tm on tm.mlb_team_id = {live_team_id}
""".format(
    live_team_id=LIVE_MLB_TEAM_ID_EXPR,
    _live_team_lateral=LIVE_TEAM_LATERAL_JOIN,
)


def _normalize_card_row(row: dict[str, Any]) -> dict[str, Any]:
    for k in ("is_on_injured_list", "is_on_active_roster"):
        if row.get(k) is None:
            row[k] = False
    if row.get("source_export_date") is not None:
        row["source_export_date"] = row["source_export_date"].isoformat()
    if row.get("birth_date") is not None:
        row["birth_date"] = row["birth_date"].isoformat()
    return row


def fetch_player_cards_list(
    conn: Any,
    *,
    season: int,
    q: str | None = None,
    tier: str | None = None,
    position_label: str | None = None,
    franchise: str | None = None,
    mlb_team_id: int | None = None,
    has_mlbam: bool | None = None,
) -> list[dict[str, Any]]:
    clauses = ["c.season = %s"]
    params: list[Any] = [season]

    if q:
        clauses.append(
            """
            (
              lower(coalesce(p.full_name, '')) like %s
              or lower(trim(concat(c.first_name, ' ', c.last_name))) like %s
              or lower(coalesce(c.franchise, '')) like %s
              or lower(coalesce(c.card_title, '')) like %s
            )
            """
        )
        needle = f"%{q.strip().lower()}%"
        params.extend([needle, needle, needle, needle])

    if tier:
        clauses.append("c.tier = %s")
        params.append(tier.strip().lower())

    if position_label:
        clauses.append("c.position_label = %s")
        params.append(position_label.strip())

    if franchise:
        clauses.append("c.franchise = %s")
        params.append(franchise.strip())

    if mlb_team_id is not None:
        clauses.append(f"{LIVE_MLB_TEAM_ID_EXPR} = %s")
        params.append(mlb_team_id)

    if has_mlbam is True:
        clauses.append("x.mlbam_id is not null")
    elif has_mlbam is False:
        clauses.append("x.mlbam_id is null")

    where = " and ".join(clauses)
    sql = f"""
    {_CARD_SELECT}
    where {where}
    order by c.card_value desc, player_name
    """

    with conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [d[0] for d in cur.description]
        return [_normalize_card_row(dict(zip(cols, row, strict=True))) for row in cur.fetchall()]


def fetch_player_card_row(
    conn: Any,
    *,
    season: int,
    card_id: int | None = None,
    mlbam_id: int | None = None,
) -> dict[str, Any] | None:
    if card_id is not None:
        clause = "c.card_id = %s"
        param: Any = card_id
    elif mlbam_id is not None:
        clause = "x.mlbam_id = %s"
        param = mlbam_id
    else:
        return None

    sql = f"""
    {_CARD_SELECT}
    where c.season = %s and {clause}
    order by c.card_value desc
    limit 1
    """
    with conn.cursor() as cur:
        cur.execute(sql, (season, param))
        row = cur.fetchone()
        if not row:
            return None
        cols = [d[0] for d in cur.description]
        return _normalize_card_row(dict(zip(cols, row, strict=True)))


def fetch_hub_player_season_stats(
    conn: Any,
    *,
    mlbam_id: int,
    season: int,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                select role, stats
                from public.player_season_standard_stats
                where mlbam_id = %s and season = %s
                """,
                (mlbam_id, season),
            )
            for role, stats in cur.fetchall():
                if role == "batter":
                    out["batting"] = stats
                elif role == "pitcher":
                    out["pitching"] = stats
    except Exception as exc:
        if getattr(exc, "pgcode", None) == "42P01":
            conn.rollback()
        else:
            raise
    return out


def _statcast_stats_only(stats: dict[str, Any] | None) -> dict[str, Any]:
    if not stats:
        return {}
    return {k: v for k, v in stats.items() if k != "standard"}


def fetch_card_filter_meta(conn: Any, *, season: int) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select distinct tier from public.pt_cards
            where season = %s order by tier
            """,
            (season,),
        )
        tiers = [r[0] for r in cur.fetchall() if r[0]]

        cur.execute(
            """
            select distinct position_label from public.pt_cards
            where season = %s order by position_label
            """,
            (season,),
        )
        positions = [r[0] for r in cur.fetchall() if r[0]]

        cur.execute(
            f"""
            select distinct tm.mlb_team_id, tm.name, tm.abbreviation
            from public.pt_cards c
            join public.player_id_crosswalk x on x.brefid = c.brefid
            left join public.player_roster_status r on r.mlbam_id = x.mlbam_id
            {LIVE_TEAM_LATERAL_JOIN}
            join public.teams tm on tm.mlb_team_id = {LIVE_MLB_TEAM_ID_EXPR}
            where c.season = %s and tm.mlb_team_id is not null
            order by name
            """,
            (season,),
        )
        teams = [
            {"mlb_team_id": r[0], "name": r[1] or r[2], "abbreviation": r[2]}
            for r in cur.fetchall()
        ]

    return {"tiers": tiers, "positions": positions, "teams": teams}


def load_player_cards_list_payload(
    cfg: AppConfig,
    *,
    season: int | None = None,
    q: str | None = None,
    tier: str | None = None,
    position_label: str | None = None,
    franchise: str | None = None,
    mlb_team_id: int | None = None,
    has_mlbam: bool | None = None,
) -> dict[str, Any]:
    season = season or cfg.mlb_season
    with pg.connection(cfg) as conn:
        cards = fetch_player_cards_list(
            conn,
            season=season,
            q=q,
            tier=tier,
            position_label=position_label,
            franchise=franchise,
            mlb_team_id=mlb_team_id,
            has_mlbam=has_mlbam,
        )
        from ptlive.api.player_pp_history import attach_builder_season_pp_summaries

        attach_builder_season_pp_summaries(conn, cards, season=season)
        meta = fetch_card_filter_meta(conn, season=season)
        with conn.cursor() as cur:
            cur.execute("select count(*) from pt_cards where season = %s", (season,))
            total = int(cur.fetchone()[0])

    return {
        "season": season,
        "total_count": total,
        "count": len(cards),
        "cards": cards,
        "filters": meta,
    }


def fetch_savant_player_stats(
    conn: Any,
    *,
    mlbam_id: int,
    season: int,
) -> dict[str, Any]:
    out: dict[str, Any] = {"fetched_at": None, "batter": None, "pitcher": None, "season": season}
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                select role, stats, fetched_at, season
                from public.savant_player_stats
                where mlbam_id = %s and season = %s
                """,
                (mlbam_id, season),
            )
            rows = cur.fetchall()
            if not rows:
                cur.execute(
                    """
                    select role, stats, fetched_at, season
                    from public.savant_player_stats
                    where mlbam_id = %s
                    order by season desc
                    """,
                    (mlbam_id,),
                )
                rows = cur.fetchall()
            if rows:
                use_season = int(rows[0][3])
                out["season"] = use_season
            for role, stats, fetched_at, row_season in rows:
                if rows and int(row_season) != out["season"]:
                    continue
                fetched_iso = fetched_at.isoformat() if fetched_at else None
                if out["fetched_at"] is None or (
                    fetched_iso and (out["fetched_at"] or "") < fetched_iso
                ):
                    out["fetched_at"] = fetched_iso
                out[str(role)] = {
                    "role": str(role),
                    "stats": _statcast_stats_only(stats if isinstance(stats, dict) else {}),
                }
    except Exception as exc:
        if getattr(exc, "pgcode", None) == "42P01":
            conn.rollback()
            out["table_missing"] = True
        else:
            raise
    return out


def load_player_card_detail_payload(
    cfg: AppConfig,
    *,
    card_id: int | None = None,
    mlbam_id: int | None = None,
    season: int | None = None,
) -> dict[str, Any] | None:
    season = season or cfg.mlb_season
    end = today_et()
    pp_1d_date = scoring_day_et()

    with pg.connection(cfg) as conn:
        card = fetch_player_card_row(
            conn, season=season, card_id=card_id, mlbam_id=mlbam_id
        )
        if not card:
            return None

        savant: dict[str, Any] = {}
        pp_performance: dict[str, Any] = {"kind": "hitter", "default_view": "hitter", "available_views": []}
        mlbam = card.get("mlbam_id")
        if mlbam is not None:
            savant = fetch_savant_player_stats(conn, mlbam_id=int(mlbam), season=season)
            pp_performance = build_player_pp_performance(conn, card, season=season)

        mlb_season_stats: dict[str, Any] = {}
        if mlbam is not None:
            mlb_season_stats = fetch_hub_player_season_stats(
                conn, mlbam_id=int(mlbam), season=season
            )

        builder_cards = fetch_builder_cards(conn, season=season, days=7, through_date=end)
        pp_card = next(
            (c for c in builder_cards if int(c["card_id"]) == int(card["card_id"])),
            None,
        )
        pp_fields: dict[str, Any] = {}
        if pp_card:
            for key in (
                "pp_bat_1d",
                "pp_sp_1d",
                "pp_rp_1d",
                "pp_pitching_1d",
                "pp_total_1d",
                "pp_bat_7d",
                "pp_sp_7d",
                "pp_rp_7d",
                "pp_pitching_7d",
                "pp_total_7d",
            ):
                if key in pp_card:
                    pp_fields[key] = pp_card[key]

    return {
        "season": season,
        "pp_window_end": end.isoformat(),
        "pp_yesterday": pp_1d_date.isoformat(),
        "card": card,
        "savant_stats": savant,
        "mlb_season_stats": mlb_season_stats,
        "pp": pp_fields,
        "pp_performance": pp_performance,
    }
