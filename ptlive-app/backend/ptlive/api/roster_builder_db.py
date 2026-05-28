"""Postgres reads for PT Live roster builder."""

from __future__ import annotations

import copy
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any

from ptlive.api.player_live_team import LIVE_MLB_TEAM_ID_EXPR, LIVE_TEAM_LATERAL_JOIN
from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.roster import scoring
from ptlive.roster.daily_pp import scoring_day_et, today_et


def _accumulate_pp_from_query(
    cur: Any,
    *,
    season: int,
    start: date,
    end: date,
) -> dict[int, dict[str, float]]:
    cur.execute(
        """
        select mlbam_id, batting, pitching
        from public.player_game_lines
        where season = %s
          and game_date >= %s
          and game_date <= %s
          and mlbam_id is not null
        """,
        (season, start, end),
    )
    pp_by_mlbam: dict[int, dict[str, float]] = {}
    for mlbam_id, batting, pitching in cur.fetchall():
        acc = pp_by_mlbam.setdefault(
            int(mlbam_id),
            {"pp_bat": 0.0, "pp_sp": 0.0, "pp_rp": 0.0},
        )
        if batting:
            acc["pp_bat"] += scoring.score_batter_game(batting).points
        if pitching:
            pit = scoring.score_pitcher_game(pitching)
            if pit is not None:
                if pit.role == "SP":
                    acc["pp_sp"] += pit.points
                else:
                    acc["pp_rp"] += pit.points
    return pp_by_mlbam


def _attach_pp_fields(
    cards: list[dict[str, Any]],
    pp_by_mlbam: dict[int, dict[str, float]],
    *,
    suffix: str,
) -> None:
    for card in cards:
        mlbam = card.get("mlbam_id")
        pp = pp_by_mlbam.get(int(mlbam)) if mlbam is not None else None
        if pp:
            card[f"pp_bat_{suffix}"] = round(pp["pp_bat"], 2)
            card[f"pp_sp_{suffix}"] = round(pp["pp_sp"], 2)
            card[f"pp_rp_{suffix}"] = round(pp["pp_rp"], 2)
            card[f"pp_pitching_{suffix}"] = round(pp["pp_sp"] + pp["pp_rp"], 2)
            card[f"pp_total_{suffix}"] = round(
                pp["pp_bat"] + pp["pp_sp"] + pp["pp_rp"], 2
            )
        else:
            card[f"pp_bat_{suffix}"] = 0.0
            card[f"pp_sp_{suffix}"] = 0.0
            card[f"pp_rp_{suffix}"] = 0.0
            card[f"pp_pitching_{suffix}"] = 0.0
            card[f"pp_total_{suffix}"] = 0.0


def _iso_ts(val: Any) -> str | None:
    if val is None:
        return None
    if hasattr(val, "isoformat"):
        return val.isoformat()
    return str(val)


def _latest_sync_finished_at(conn: Any, sync_kinds: list[str]) -> str | None:
    if not sync_kinds:
        return None
    with conn.cursor() as cur:
        cur.execute(
            """
            select finished_at
            from public.sync_runs
            where sync_kind = any(%s::text[])
              and status = 'success'
              and finished_at is not null
            order by finished_at desc
            limit 1
            """,
            (sync_kinds,),
        )
        row = cur.fetchone()
    return _iso_ts(row[0]) if row else None


def _max_rotowire_imported_at(conn: Any, *, season: int, slate_date: str) -> str | None:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select max(imported_at)
                from public.rotowire_imports
                where season = %s
                  and slate_date = %s::date
                  and superseded_at is null
                """,
                (season, slate_date),
            )
            row = cur.fetchone()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return None
            raise
    return _iso_ts(row[0]) if row else None


def _max_thebatx_imported_at(
    conn: Any, *, season: int, slate_date: str, projection_role: str
) -> str | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            select max(imported_at)
            from public.thebatx_imports
            where season = %s
              and slate_date = %s::date
              and projection_role = %s
              and superseded_at is null
            """,
            (season, slate_date, projection_role),
        )
        row = cur.fetchone()
    return _iso_ts(row[0]) if row else None


def _max_games_updated_at(conn: Any, *, season: int, game_date: str) -> str | None:
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select max(updated_at)
                from public.games
                where season = %s and game_date = %s::date
                """,
                (season, game_date),
            )
        except Exception as exc:
            if getattr(exc, "pgcode", None) in ("42P01", "42703"):
                conn.rollback()
                return None
            raise
        row = cur.fetchone()
    return _iso_ts(row[0]) if row else None


def build_data_sources(
    conn: Any,
    *,
    season: int,
    payload: dict[str, Any],
) -> list[dict[str, Any]]:
    """Per-integration slate date and last successful refresh for the roster builder UI."""
    from ptlive.api.integrations_db import latest_pt_card_import, latest_savant_sync
    from ptlive.db import odds_api as odds_db
    from ptlive.roster.daily_pp import scoring_day_et

    scoring_slate = payload.get("scoring_slate") or payload.get("builder_slate") or {}
    builder_slate = payload.get("builder_slate") or {}
    scoring_day = scoring_slate.get("scoring_day") or scoring_day_et().isoformat()
    active_slate = scoring_slate.get("slate_date")
    matchups = payload.get("matchups") or {}
    thebatx = payload.get("thebatx") or {}
    rp_pool = payload.get("rp_pool") or {}
    sp_meta = thebatx.get("sp") or {}

    sources: list[dict[str, Any]] = []

    pt = latest_pt_card_import(conn, season=season)
    sources.append(
        {
            "id": "pt_cards",
            "label": "PT Live cards",
            "slate_date": None,
            "last_updated": _iso_ts(pt.get("imported_at")) if pt else None,
        }
    )

    sources.append(
        {
            "id": "mlb_roster",
            "label": "Roster & IL",
            "slate_date": scoring_day,
            "last_updated": _latest_sync_finished_at(
                conn, ["rosters", "rosters+transactions"]
            ),
        }
    )

    sources.append(
        {
            "id": "boxscores",
            "label": "Boxscores / PP",
            "slate_date": payload.get("pp_window_end"),
            "last_updated": _latest_sync_finished_at(
                conn, ["boxscores", "boxscores-live", "boxscores-season"]
            ),
        }
    )

    matchup_date = active_slate or matchups.get("matchup_date")
    sources.append(
        {
            "id": "probable_sp",
            "label": "Opp SP probables",
            "slate_date": matchup_date,
            "last_updated": (
                _max_games_updated_at(conn, season=season, game_date=matchup_date)
                if matchup_date
                else None
            ),
        }
    )

    batx_slate = active_slate or thebatx.get("slate_date")
    sources.append(
        {
            "id": "thebatx_hitters",
            "label": "THE BAT X (hitters)",
            "slate_date": batx_slate,
            "last_updated": (
                _max_thebatx_imported_at(
                    conn, season=season, slate_date=batx_slate, projection_role="hitter"
                )
                if batx_slate
                else None
            ),
        }
    )

    sp_slate = sp_meta.get("slate_date") or batx_slate
    sources.append(
        {
            "id": "thebatx_sp",
            "label": "THE BAT X (SP)",
            "slate_date": sp_slate,
            "last_updated": (
                _max_thebatx_imported_at(
                    conn, season=season, slate_date=sp_slate, projection_role="sp"
                )
                if sp_slate
                else None
            ),
        }
    )

    rw_slate = active_slate or (payload.get("rotowire") or {}).get("slate_date")
    sources.append(
        {
            "id": "rotowire",
            "label": "RotoWire",
            "slate_date": rw_slate,
            "last_updated": (
                _max_rotowire_imported_at(conn, season=season, slate_date=rw_slate)
                if rw_slate
                else None
            ),
        }
    )

    vegas_slate = active_slate or rp_pool.get("slate_date")
    odds_run = odds_db.latest_odds_run(conn)
    odds_at: str | None = None
    if odds_run and odds_run.get("status") == "success":
        odds_at = _iso_ts(odds_run.get("finished_at"))
    elif odds_run:
        odds_at = _iso_ts(odds_run.get("started_at"))
    sources.append(
        {
            "id": "vegas",
            "label": "Vegas game lines",
            "slate_date": vegas_slate,
            "last_updated": odds_at,
        }
    )

    savant_run = latest_savant_sync(conn)
    savant_at = None
    if savant_run and savant_run.get("status") == "success":
        savant_at = _iso_ts(savant_run.get("finished_at"))
    sources.append(
        {
            "id": "savant",
            "label": "Statcast (Savant)",
            "slate_date": str(season),
            "last_updated": savant_at,
        }
    )

    return sources


def fetch_builder_cards(
    conn: Any,
    *,
    season: int,
    days: int,
    through_date: date | None = None,
) -> list[dict[str, Any]]:
    """
    Live PT cards with injury status and rolling PP from boxscore lines.
    """
    end = through_date or today_et()
    start = end - timedelta(days=max(days - 1, 0))

    with conn.cursor() as cur:
        cur.execute(
            f"""
            select
              c.card_id,
              c.brefid,
              x.mlbam_id,
              coalesce(p.full_name, trim(concat(c.first_name, ' ', c.last_name))) as player_name,
              p.bat_side,
              c.card_value,
              c.tier,
              c.position_code,
              c.position_label,
              c.pitcher_subtype,
              c.is_two_way,
              c.franchise,
              {LIVE_MLB_TEAM_ID_EXPR} as mlb_team_id,
              tm.abbreviation as mlb_team_abbr,
              r.roster_status_code,
              r.roster_status_description,
              r.injury_note,
              r.is_on_injured_list,
              r.is_on_active_roster
            from public.pt_cards c
            left join public.player_id_crosswalk x on x.brefid = c.brefid
            left join public.players p on p.mlbam_id = x.mlbam_id
            left join public.player_roster_status r on r.mlbam_id = x.mlbam_id
            {LIVE_TEAM_LATERAL_JOIN}
            left join public.teams tm on tm.mlb_team_id = {LIVE_MLB_TEAM_ID_EXPR}
            where c.season = %s
            order by c.card_value desc, player_name
            """,
            (season,),
        )
        cols = [d[0] for d in cur.description]
        cards = [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]

        pp_7d = _accumulate_pp_from_query(cur, season=season, start=start, end=end)
        _attach_pp_fields(cards, pp_7d, suffix="7d")

        # Single-day fetches use the scoring slate (8 AM ET rollover); roster 7d uses calendar yesterday.
        pp_1d_date = scoring_day_et() if days <= 1 else today_et() - timedelta(days=1)
        pp_1d = _accumulate_pp_from_query(
            cur, season=season, start=pp_1d_date, end=pp_1d_date
        )
        _attach_pp_fields(cards, pp_1d, suffix="1d")

    for card in cards:
        for k in ("is_on_injured_list", "is_on_active_roster"):
            if card.get(k) is None:
                card[k] = False

    return cards


_BUILDER_CACHE_TTL_S = 90.0
_builder_cache_lock = threading.Lock()
_builder_cache: dict[tuple[int, int], tuple[float, dict[str, Any]]] = {}


def _fetch_cards_for_builder(
    cfg: AppConfig, *, season: int, days: int, end: date
) -> list[dict[str, Any]]:
    with pg.connection(cfg) as conn:
        return fetch_builder_cards(conn, season=season, days=days, through_date=end)


def load_builder_payload(
    cfg: AppConfig,
    *,
    season: int | None = None,
    days: int = 7,
    use_cache: bool = True,
) -> dict[str, Any]:
    season = season or cfg.mlb_season
    cache_key = (season, days)
    if use_cache:
        now = time.time()
        with _builder_cache_lock:
            hit = _builder_cache.get(cache_key)
            if hit is not None and hit[0] > now:
                return hit[1]

    end = today_et()
    start = end - timedelta(days=max(days - 1, 0))
    yesterday = end - timedelta(days=1)

    from ptlive.roster.builder_slate import resolve_both_slates

    with ThreadPoolExecutor(max_workers=2) as pool:
        slates_future = pool.submit(resolve_both_slates, cfg)
        cards_future = pool.submit(
            _fetch_cards_for_builder, cfg, season=season, days=days, end=end
        )
        builder_slate, scoring_slate, schedules = slates_future.result()
        cards = cards_future.result()

    slate_date = date.fromisoformat(builder_slate["slate_date"])
    scoring_slate_date = date.fromisoformat(scoring_slate["slate_date"])
    builder_games = schedules.get(slate_date.isoformat(), [])

    with pg.connection(cfg) as conn:
        from ptlive.roster.probable_matchups import attach_hitter_probable_matchups

        from ptlive.roster.roster_savant import attach_builder_savant

        matchup_meta = attach_hitter_probable_matchups(
            cards,
            cfg=cfg,
            conn=conn,
            season=season,
            game_date=slate_date,
            games=builder_games,
        )
        attach_builder_savant(conn, cards, season=season)
        from ptlive.roster.roster_h2h import attach_builder_h2h_matchups

        h2h_meta = attach_builder_h2h_matchups(conn, cards, season=season)
        from ptlive.api.player_pp_history import attach_builder_season_pp_summaries

        attach_builder_season_pp_summaries(conn, cards, season=season)
        from ptlive.roster.thebatx_attach import (
            attach_thebatx_batter_pp,
            attach_thebatx_sp_pp,
        )

        thebatx_bat = attach_thebatx_batter_pp(
            conn, cards, season=season, slate_date=slate_date
        )
        thebatx_sp = attach_thebatx_sp_pp(
            conn, cards, season=season, slate_date=slate_date
        )
        thebatx_meta = {**thebatx_bat, "sp": thebatx_sp}
        from ptlive.roster.rotowire_attach import attach_rotowire_pp

        rotowire_meta = attach_rotowire_pp(
            conn, cards, season=season, slate_date=slate_date
        )
        from ptlive.roster.sp_pool_enrich import attach_sp_pool_context

        sp_pool_meta = attach_sp_pool_context(
            conn,
            cards,
            cfg=cfg,
            season=season,
            slate_date=slate_date,
            games=builder_games,
        )
        from ptlive.roster.batter_pool_enrich import attach_batter_pool_context

        batter_pool_meta = attach_batter_pool_context(
            conn, cards, season=season, slate_date=slate_date
        )
        from ptlive.roster.rp_pool_enrich import attach_rp_pool_context

        rp_context_meta = attach_rp_pool_context(
            conn, cards, season=season, slate_date=slate_date
        )
        from ptlive.db.saved_rosters import fetch_saved_roster_meta

        saved_roster = fetch_saved_roster_meta(
            conn, season=season, slate_date=scoring_slate_date
        )
        saved_roster_builder = (
            fetch_saved_roster_meta(conn, season=season, slate_date=slate_date)
            if slate_date != scoring_slate_date
            else None
        )
        card_count = 0
        with conn.cursor() as cur:
            cur.execute("select count(*) from pt_cards where season = %s", (season,))
            card_count = int(cur.fetchone()[0])

        payload = {
            "season": season,
            "pp_window_days": days,
            "pp_window_start": start.isoformat(),
            "pp_window_end": end.isoformat(),
            "pp_yesterday": yesterday.isoformat(),
            "card_count": card_count,
            "cards": cards,
            "builder_slate": builder_slate,
            "scoring_slate": scoring_slate,
            "saved_roster": saved_roster,
            "saved_roster_builder": saved_roster_builder,
            "matchups": matchup_meta,
            "h2h_matchups": h2h_meta,
            "thebatx": thebatx_meta,
            "rotowire": rotowire_meta,
            "sp_pool": sp_pool_meta,
            "batter_pool": batter_pool_meta,
            "rp_pool": rp_context_meta,
        }
        payload["data_sources"] = build_data_sources(
            conn, season=season, payload=payload
        )

    if use_cache:
        with _builder_cache_lock:
            _builder_cache[cache_key] = (time.time() + _BUILDER_CACHE_TTL_S, payload)
    return payload


def builder_payload_for_slot(
    base: dict[str, Any],
    *,
    cfg: AppConfig,
    season: int,
    slot: str,
) -> dict[str, Any]:
    """Apply slot-specific PP fields without rebuilding the full card pool."""
    from ptlive.roster.roster_pp_period import attach_pp_period_for_slot
    from ptlive.roster.rules import ALL_SLOTS, eligible_for_slot, pp_for_slot

    slot = slot.strip().upper()
    if slot not in ALL_SLOTS:
        raise ValueError(f"Unknown slot: {slot}")

    payload = copy.copy(base)
    cards = [dict(c) for c in base["cards"]]
    with pg.connection(cfg) as conn:
        attach_pp_period_for_slot(conn, cards, season=season, slot=slot)
    for card in cards:
        card["eligible"] = eligible_for_slot(
            position_code=str(card.get("position_code") or ""),
            pitcher_subtype=card.get("pitcher_subtype"),
            slot=slot,
            is_two_way=bool(card.get("is_two_way")),
            brefid=card.get("brefid"),
        )
        card["pp_for_slot"] = round(
            pp_for_slot(
                slot=slot,
                pp_bat=float(card.get("pp_bat_period") or 0),
                pp_sp=float(card.get("pp_sp_period") or 0),
                pp_rp=float(card.get("pp_rp_period") or 0),
            ),
            2,
        )
        card["pp_for_slot_1d"] = round(
            pp_for_slot(
                slot=slot,
                pp_bat=float(card.get("pp_bat_1d") or 0),
                pp_sp=float(card.get("pp_sp_1d") or 0),
                pp_rp=float(card.get("pp_rp_1d") or 0),
            ),
            2,
        )
    payload["cards"] = cards
    return payload


def invalidate_builder_cache(*, season: int | None = None) -> None:
    with _builder_cache_lock:
        if season is None:
            _builder_cache.clear()
        else:
            keys = [k for k in _builder_cache if k[0] == season]
            for key in keys:
                del _builder_cache[key]


def fetch_daily_game_lines(
    conn: Any,
    *,
    season: int,
    game_date: date,
) -> dict[
    int,
    list[
        tuple[
            dict[str, Any] | None,
            dict[str, Any] | None,
            str | None,
            str | None,
        ]
    ],
]:
    """mlbam_id -> (batting, pitching, game_state, live_score_line) for one calendar day."""
    from ptlive.roster.game_status import is_game_in_progress
    from ptlive.roster.live_score import format_live_score_line

    with conn.cursor() as cur:
        cur.execute(
            """
            select
              pgl.mlbam_id,
              pgl.batting,
              pgl.pitching,
              g.abstract_game_state as game_state,
              g.detailed_state,
              pgl.team_side,
              away.abbreviation as away_abbr,
              home.abbreviation as home_abbr,
              g.linescore_away_runs,
              g.linescore_home_runs,
              g.linescore_inning,
              g.linescore_inning_half
            from public.player_game_lines pgl
            join public.games g on g.game_pk = pgl.game_pk
            join public.teams away on away.mlb_team_id = g.away_team_id
            join public.teams home on home.mlb_team_id = g.home_team_id
            where pgl.season = %s
              and pgl.game_date = %s
              and pgl.mlbam_id is not null
            """,
            (season, game_date),
        )
        out: dict[
            int,
            list[
                tuple[
                    dict[str, Any] | None,
                    dict[str, Any] | None,
                    str | None,
                    str | None,
                ]
            ],
        ] = {}
        for row in cur.fetchall():
            (
                mlbam_id,
                batting,
                pitching,
                game_state,
                detailed_state,
                team_side,
                away_abbr,
                home_abbr,
                away_runs,
                home_runs,
                inning,
                inning_half,
            ) = row
            live_line: str | None = None
            if is_game_in_progress(game_state, detailed_state):
                live_line = format_live_score_line(
                    team_side=team_side,
                    away_abbr=away_abbr,
                    home_abbr=home_abbr,
                    away_runs=away_runs,
                    home_runs=home_runs,
                    inning=inning,
                    inning_half=inning_half,
                )
            out.setdefault(int(mlbam_id), []).append(
                (batting, pitching, game_state, live_line)
            )
        return out


def fetch_player_game_day_lines(
    conn: Any,
    *,
    season: int,
    game_date: date,
    mlbam_id: int,
    game_pk: int,
) -> list[
    tuple[
        dict[str, Any] | None,
        dict[str, Any] | None,
        str | None,
        str | None,
    ]
]:
    """One player's batting/pitching lines for a single game (PP tooltip)."""
    from ptlive.roster.game_status import is_game_in_progress
    from ptlive.roster.live_score import format_live_score_line

    with conn.cursor() as cur:
        cur.execute(
            """
            select
              pgl.batting,
              pgl.pitching,
              g.abstract_game_state as game_state,
              g.detailed_state,
              pgl.team_side,
              away.abbreviation as away_abbr,
              home.abbreviation as home_abbr,
              g.linescore_away_runs,
              g.linescore_home_runs,
              g.linescore_inning,
              g.linescore_inning_half
            from public.player_game_lines pgl
            join public.games g on g.game_pk = pgl.game_pk
            join public.teams away on away.mlb_team_id = g.away_team_id
            join public.teams home on home.mlb_team_id = g.home_team_id
            where pgl.season = %s
              and pgl.game_date = %s
              and pgl.mlbam_id = %s
              and pgl.game_pk = %s
            """,
            (season, game_date, mlbam_id, game_pk),
        )
        row = cur.fetchone()
    if not row:
        return []
    (
        batting,
        pitching,
        game_state,
        detailed_state,
        team_side,
        away_abbr,
        home_abbr,
        away_runs,
        home_runs,
        inning,
        inning_half,
    ) = row
    live_line: str | None = None
    if is_game_in_progress(game_state, detailed_state):
        live_line = format_live_score_line(
            team_side=team_side,
            away_abbr=away_abbr,
            home_abbr=home_abbr,
            away_runs=away_runs,
            home_runs=home_runs,
            inning=inning,
            inning_half=inning_half,
        )
    return [(batting, pitching, game_state, live_line)]


def load_daily_pp_payload(
    cfg: AppConfig,
    *,
    slot: str,
    game_date: date | None = None,
    assignments: dict[str, int] | None = None,
) -> dict[str, Any]:
    from ptlive.roster.daily_pp import (
        build_daily_pp_rows,
        columns_for_mode,
        roster_daily_total,
        scoring_mode_for_slot,
        today_et,
    )

    season = cfg.mlb_season
    day = game_date or today_et()
    mode = scoring_mode_for_slot(slot)

    with pg.connection(cfg) as conn:
        cards = fetch_builder_cards(conn, season=season, days=1, through_date=day)
        lines_by_mlbam = fetch_daily_game_lines(conn, season=season, game_date=day)

    rows = build_daily_pp_rows(
        cards, slot=slot, game_date=day, lines_by_mlbam=lines_by_mlbam
    )
    cards_by_id = {int(c["card_id"]): c for c in cards}
    roster_pp = 0.0
    if assignments:
        roster_pp = roster_daily_total(assignments, cards_by_id, lines_by_mlbam)

    return {
        "date": day.isoformat(),
        "slot": slot,
        "scoring_mode": mode,
        "columns": columns_for_mode(mode),
        "rows": rows,
        "roster_daily_pp": roster_pp,
    }


def load_roster_daily_pp_total(
    cfg: AppConfig,
    *,
    assignments: dict[str, int],
    game_date: date | None = None,
) -> dict[str, Any]:
    from ptlive.roster.daily_pp import roster_daily_total, today_et

    season = cfg.mlb_season
    day = game_date or today_et()
    with pg.connection(cfg) as conn:
        cards = fetch_builder_cards(conn, season=season, days=1, through_date=day)
        lines_by_mlbam = fetch_daily_game_lines(conn, season=season, game_date=day)
    cards_by_id = {int(c["card_id"]): c for c in cards}
    total = roster_daily_total(assignments, cards_by_id, lines_by_mlbam)
    return {"date": day.isoformat(), "roster_daily_pp": total}


def load_card_pp_detail(
    cfg: AppConfig,
    *,
    card_id: int,
    slot: str | None = None,
    game_date: date | None = None,
    game_pk: int | None = None,
) -> dict[str, Any] | None:
    from ptlive.roster.daily_pp import build_card_pp_detail, scoring_day_et

    season = cfg.mlb_season
    day = game_date or scoring_day_et()

    with pg.connection(cfg) as conn:
        cards = fetch_builder_cards(conn, season=season, days=1, through_date=day)
        card = next((c for c in cards if int(c["card_id"]) == int(card_id)), None)
        if not card:
            return None
        mlbam = card.get("mlbam_id")
        if game_pk is not None and mlbam is not None:
            line_pairs = fetch_player_game_day_lines(
                conn,
                season=season,
                game_date=day,
                mlbam_id=int(mlbam),
                game_pk=int(game_pk),
            )
            lines_by_mlbam = {int(mlbam): line_pairs}
        else:
            lines_by_mlbam = fetch_daily_game_lines(conn, season=season, game_date=day)

    detail = build_card_pp_detail(card, lines_by_mlbam, slot=slot)
    if not detail:
        return None

    return {
        "date": day.isoformat(),
        "slot": (slot or "overall").strip().upper() or "OVERALL",
        **detail,
    }


def fetch_cards_for_validation(
    conn: Any,
    *,
    season: int,
    card_ids: list[int],
) -> dict[int, dict[str, Any]]:
    if not card_ids:
        return {}
    with conn.cursor() as cur:
        cur.execute(
            """
            select
              c.card_id,
              c.brefid,
              x.mlbam_id,
              c.card_value,
              c.position_code,
              c.pitcher_subtype,
              c.is_two_way,
              coalesce(p.full_name, trim(concat(c.first_name, ' ', c.last_name))) as player_name
            from public.pt_cards c
            left join public.player_id_crosswalk x on x.brefid = c.brefid
            left join public.players p on p.mlbam_id = x.mlbam_id
            where c.season = %s and c.card_id = any(%s::int[])
            """,
            (season, card_ids),
        )
        cols = [d[0] for d in cur.description]
        return {
            int(row[0]): dict(zip(cols, row, strict=True))
            for row in cur.fetchall()
        }


def save_roster_for_slate(
    cfg: AppConfig,
    *,
    season: int,
    slate_date: date,
    assignments: dict[str, int],
) -> dict[str, Any]:
    from ptlive.db.saved_rosters import upsert_saved_roster
    from ptlive.roster.assignment_validate import validate_roster_assignments
    from ptlive.roster.rules import ALL_SLOTS

    normalized: dict[str, int] = {}
    for slot in ALL_SLOTS:
        raw = assignments.get(slot)
        if raw is None:
            continue
        try:
            normalized[slot] = int(raw)
        except (TypeError, ValueError):
            continue

    card_ids = list(normalized.values())
    with pg.connection(cfg) as conn:
        cards_by_id = fetch_cards_for_validation(
            conn, season=season, card_ids=card_ids
        )
        check = validate_roster_assignments(normalized, cards_by_id)
        if not check["valid"]:
            return {
                "ok": False,
                "slate_date": slate_date.isoformat(),
                "violations": check["violations"],
                "filled_slots": check["filled_slots"],
                "required_slots": check["required_slots"],
            }

        from ptlive.roster.roster_summary_metrics import (
            compute_roster_summary_metrics,
            enrich_cards_for_roster_metrics,
        )

        metric_cards = list(cards_by_id.values())
        enrich_cards_for_roster_metrics(
            conn, metric_cards, season=season, slate_date=slate_date
        )
        metrics = compute_roster_summary_metrics(normalized, cards_by_id)

        saved_at = upsert_saved_roster(
            conn,
            season=season,
            slate_date=slate_date,
            assignments=normalized,
            metrics=metrics,
        )

    return {
        "ok": True,
        "season": season,
        "slate_date": slate_date.isoformat(),
        "saved_at": saved_at,
        "assignments": normalized,
        "metrics": metrics,
    }
