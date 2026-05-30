"""Postgres-backed sync (uses DIRECT_URL / DATABASE_URL; bypasses REST + RLS)."""

from __future__ import annotations

import os
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from datetime import datetime as datetime_type
from typing import Any, Generator
from uuid import UUID

import psycopg2
import psycopg2.extras
import psycopg2.pool

from ptlive.sync.boxscore_fetch import GameRow, PlayerGameLineRow
from ptlive.config import AppConfig
from ptlive.sync.mlb_fetch import (
    PlayerBioRow,
    RosterRow,
    TeamRow,
    TransactionRow,
)

_pools: dict[str, psycopg2.pool.ThreadedConnectionPool] = {}
_pools_lock = threading.Lock()


def _pool_max_connections() -> int:
    raw = os.environ.get("PTLIVE_PG_POOL_MAX", "8").strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 8


def _pool_for_url(url: str) -> psycopg2.pool.ThreadedConnectionPool:
    with _pools_lock:
        existing = _pools.get(url)
        if existing is not None:
            return existing
        maxconn = _pool_max_connections()
        pool = psycopg2.pool.ThreadedConnectionPool(1, maxconn, url)
        _pools[url] = pool
        return pool


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connection(cfg: AppConfig) -> Generator[Any, None, None]:
    pool = _pool_for_url(cfg.database_url)
    conn = pool.getconn()
    try:
        yield conn
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        pool.putconn(conn)


def start_sync_run(conn: Any, sync_kind: str) -> UUID:
    with conn.cursor() as cur:
        cur.execute(
            """
            insert into sync_runs (sync_kind, status)
            values (%s, 'running')
            returning id
            """,
            (sync_kind,),
        )
        run_id = cur.fetchone()[0]
    conn.commit()
    return UUID(str(run_id))


def fail_stale_sync_runs(conn: Any, *, max_age_minutes: int = 20) -> int:
    """Mark orphaned ``running`` rows failed (e.g. API crash or hung job)."""
    msg = "Sync run timed out or was interrupted before completion"
    finished = _iso_now()
    n = 0
    with conn.cursor() as cur:
        cur.execute(
            """
            update sync_runs set
              status = 'failed',
              finished_at = %s,
              error_message = coalesce(error_message, %s)
            where status = 'running'
              and started_at < now() - (%s * interval '1 minute')
            """,
            (finished, msg, max_age_minutes),
        )
        n += cur.rowcount
        cur.execute(
            """
            update integration_sync_runs set
              status = 'failed',
              finished_at = %s,
              error_message = coalesce(error_message, %s)
            where status = 'running'
              and started_at < now() - (%s * interval '1 minute')
            """,
            (finished, msg, max_age_minutes),
        )
        n += cur.rowcount
    conn.commit()
    return n


def finish_sync_run(
    conn: Any,
    run_id: UUID,
    *,
    status: str,
    rows_teams: int = 0,
    rows_players: int = 0,
    rows_roster: int = 0,
    rows_transactions: int = 0,
    rows_games: int = 0,
    rows_boxscores: int = 0,
    rows_player_lines: int = 0,
    error_message: str | None = None,
    watermark_date: str | None = None,
) -> None:
    try:
        conn.rollback()
    except Exception:
        pass
    with conn.cursor() as cur:
        cur.execute(
            """
            update sync_runs set
              status = %s,
              finished_at = %s,
              rows_teams = %s,
              rows_players = %s,
              rows_roster = %s,
              rows_transactions = %s,
              rows_games = %s,
              rows_boxscores = %s,
              rows_player_lines = %s,
              error_message = %s,
              watermark_date = %s
            where id = %s
            """,
            (
                status,
                _iso_now(),
                rows_teams,
                rows_players,
                rows_roster,
                rows_transactions,
                rows_games,
                rows_boxscores,
                rows_player_lines,
                error_message,
                watermark_date,
                str(run_id),
            ),
        )
    conn.commit()


def upsert_teams(conn: Any, teams: list[TeamRow]) -> int:
    if not teams:
        return 0
    rows = [
        (
            t.mlb_team_id,
            t.abbreviation,
            t.name,
            t.team_name,
            t.location_name,
            t.team_code,
            t.file_code,
            t.league_id,
            t.division_id,
            t.season,
            _iso_now(),
        )
        for t in teams
    ]
    sql = """
        insert into teams (
          mlb_team_id, abbreviation, name, team_name, location_name,
          team_code, file_code, league_id, division_id, season, updated_at
        ) values %s
        on conflict (mlb_team_id) do update set
          abbreviation = excluded.abbreviation,
          name = excluded.name,
          team_name = excluded.team_name,
          location_name = excluded.location_name,
          team_code = excluded.team_code,
          file_code = excluded.file_code,
          league_id = excluded.league_id,
          division_id = excluded.division_id,
          season = excluded.season,
          updated_at = excluded.updated_at
    """
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, rows, page_size=100)
    conn.commit()
    return len(rows)


def upsert_players_minimal(conn: Any, rosters: list[RosterRow]) -> int:
    seen: dict[int, str] = {r.mlbam_id: r.full_name for r in rosters}
    rows = [(pid, name) for pid, name in seen.items()]
    sql = """
        insert into players (mlbam_id, full_name)
        values %s
        on conflict (mlbam_id) do update set full_name = excluded.full_name
    """
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, rows, page_size=200)
    conn.commit()
    return len(rows)


def upsert_player_bios(conn: Any, bios: list[PlayerBioRow]) -> int:
    if not bios:
        return 0
    rows = [
        (
            b.mlbam_id,
            b.full_name,
            b.first_name,
            b.last_name,
            b.use_name,
            b.birth_date,
            b.height,
            b.weight_pounds,
            b.primary_position_abbr,
            b.bat_side,
            b.pitch_hand,
            b.primary_number,
            b.name_slug,
            b.mlb_debut_date,
            b.is_active,
        )
        for b in bios
    ]
    sql = """
        insert into players (
          mlbam_id, full_name, first_name, last_name, use_name, birth_date,
          height, weight_pounds,
          primary_position_abbr, bat_side, pitch_hand, primary_number,
          name_slug, mlb_debut_date, is_active
        ) values %s
        on conflict (mlbam_id) do update set
          full_name = excluded.full_name,
          first_name = excluded.first_name,
          last_name = excluded.last_name,
          use_name = excluded.use_name,
          birth_date = excluded.birth_date,
          height = excluded.height,
          weight_pounds = excluded.weight_pounds,
          primary_position_abbr = excluded.primary_position_abbr,
          bat_side = excluded.bat_side,
          pitch_hand = excluded.pitch_hand,
          primary_number = excluded.primary_number,
          name_slug = excluded.name_slug,
          mlb_debut_date = excluded.mlb_debut_date,
          is_active = excluded.is_active,
          updated_at = now()
    """
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, rows, page_size=200)
    conn.commit()
    return len(rows)


def upsert_player_season_standard_stats(
    conn: Any,
    *,
    season: int,
    batters: dict[int, dict[str, Any]],
    pitchers: dict[int, dict[str, Any]],
    fetched_at: str,
) -> int:
    rows: list[tuple[Any, ...]] = []
    for mlbam_id, stats in batters.items():
        rows.append(
            (season, int(mlbam_id), "batter", psycopg2.extras.Json(stats), fetched_at)
        )
    for mlbam_id, stats in pitchers.items():
        rows.append(
            (season, int(mlbam_id), "pitcher", psycopg2.extras.Json(stats), fetched_at)
        )
    if not rows:
        return 0
    sql = """
        insert into player_season_standard_stats (
          season, mlbam_id, role, stats, fetched_at
        ) values %s
        on conflict (season, mlbam_id, role) do update set
          stats = excluded.stats,
          fetched_at = excluded.fetched_at
    """
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, rows, page_size=500)
    conn.commit()
    return len(rows)


def upsert_roster_status(
    conn: Any,
    rosters: list[RosterRow],
    *,
    status_dates: dict[int, str | None],
    sync_marker: str,
) -> int:
    if not rosters:
        return 0
    # MLB roster payloads may list the same player twice; PK is mlbam_id.
    by_id: dict[int, RosterRow] = {}
    for r in rosters:
        by_id[r.mlbam_id] = r
    rosters = list(by_id.values())
    rows = [
        (
            r.mlbam_id,
            r.mlb_team_id,
            r.jersey_number,
            r.roster_position_abbr,
            r.roster_status_code,
            r.roster_status_description,
            r.injury_note,
            r.is_on_injured_list,
            r.is_on_active_roster,
            status_dates.get(r.mlbam_id),
            "40Man",
            sync_marker,
        )
        for r in rosters
    ]
    sql = """
        insert into player_roster_status (
          mlbam_id, mlb_team_id, jersey_number, roster_position_abbr,
          roster_status_code, roster_status_description, injury_note,
          is_on_injured_list, is_on_active_roster, status_date, roster_type, synced_at
        ) values %s
        on conflict (mlbam_id) do update set
          mlb_team_id = excluded.mlb_team_id,
          jersey_number = excluded.jersey_number,
          roster_position_abbr = excluded.roster_position_abbr,
          roster_status_code = excluded.roster_status_code,
          roster_status_description = excluded.roster_status_description,
          injury_note = excluded.injury_note,
          is_on_injured_list = excluded.is_on_injured_list,
          is_on_active_roster = excluded.is_on_active_roster,
          status_date = excluded.status_date,
          roster_type = excluded.roster_type,
          synced_at = excluded.synced_at
    """
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, rows, page_size=200)
    conn.commit()
    return len(rows)


def prune_stale_roster(conn: Any, sync_marker: str) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "delete from player_roster_status where synced_at < %s",
            (sync_marker,),
        )
        n = cur.rowcount
    conn.commit()
    return n


def _known_team_ids(conn: Any) -> set[int]:
    with conn.cursor() as cur:
        cur.execute("select mlb_team_id from teams")
        return {int(r[0]) for r in cur.fetchall()}


def _known_mlbam_ids(conn: Any) -> set[int]:
    with conn.cursor() as cur:
        cur.execute("select mlbam_id from players")
        return {int(r[0]) for r in cur.fetchall()}


def insert_transactions(conn: Any, transactions: list[TransactionRow]) -> int:
    if not transactions:
        return 0
    team_ids = _known_team_ids(conn)
    mlbam_ids = _known_mlbam_ids(conn)
    rows = []
    for t in transactions:
        mlbam_id = t.mlbam_id if t.mlbam_id in mlbam_ids else None
        from_team_id = t.from_team_id if t.from_team_id in team_ids else None
        to_team_id = t.to_team_id if t.to_team_id in team_ids else None
        rows.append(
            (
                t.transaction_id,
                mlbam_id,
                t.transaction_date,
                t.effective_date,
                t.resolution_date,
                t.type_code,
                t.type_desc,
                t.description,
                from_team_id,
                to_team_id,
                _iso_now(),
            )
        )
    sql = """
        insert into transactions (
          transaction_id, mlbam_id, transaction_date, effective_date,
          resolution_date, type_code, type_desc, description,
          from_team_id, to_team_id, fetched_at
        ) values %s
        on conflict (transaction_id) do nothing
    """
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, rows, page_size=200)
    conn.commit()
    return len(rows)


def upsert_games(conn: Any, games: list[GameRow]) -> int:
    if not games:
        return 0
    rows = [
        (
            g.game_pk,
            g.season,
            g.game_date,
            g.game_type,
            g.away_team_id,
            g.home_team_id,
            g.abstract_game_state,
            g.detailed_state,
            g.scheduled_instant,
            _iso_now(),
        )
        for g in games
    ]
    sql = """
        insert into games (
          game_pk, season, game_date, game_type, away_team_id, home_team_id,
          abstract_game_state, detailed_state, scheduled_instant, updated_at
        ) values %s
        on conflict (game_pk) do update set
          season = excluded.season,
          game_date = excluded.game_date,
          game_type = excluded.game_type,
          away_team_id = excluded.away_team_id,
          home_team_id = excluded.home_team_id,
          abstract_game_state = excluded.abstract_game_state,
          detailed_state = excluded.detailed_state,
          scheduled_instant = excluded.scheduled_instant,
          updated_at = excluded.updated_at
    """
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, rows, page_size=100)
    conn.commit()
    return len(rows)


def boxscore_is_fresh(conn: Any, game_pk: int, *, fresh_minutes: int) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            select 1 from games
            where game_pk = %s
              and abstract_game_state = 'Final'
              and boxscore_fetched_at >= now() - (%s * interval '1 minute')
            """,
            (game_pk, fresh_minutes),
        )
        return cur.fetchone() is not None


def mark_boxscore_synced(
    conn: Any,
    game_pk: int,
    *,
    abstract_game_state: str | None,
    detailed_state: str | None,
    linescore: dict[str, Any] | None = None,
) -> None:
    ls = linescore or {}
    is_final = abstract_game_state == "Final"
    if is_final:
        away_runs = home_runs = inning = None
        inning_half = None
    else:
        away_runs = ls.get("linescore_away_runs")
        home_runs = ls.get("linescore_home_runs")
        inning = ls.get("linescore_inning")
        inning_half = ls.get("linescore_inning_half")
    with conn.cursor() as cur:
        cur.execute(
            """
            update games set
              abstract_game_state = coalesce(%s, abstract_game_state),
              detailed_state = coalesce(%s, detailed_state),
              boxscore_fetched_at = %s,
              linescore_away_runs = %s,
              linescore_home_runs = %s,
              linescore_inning = %s,
              linescore_inning_half = %s,
              updated_at = %s
            where game_pk = %s
            """,
            (
                abstract_game_state,
                detailed_state,
                _iso_now(),
                away_runs,
                home_runs,
                inning,
                inning_half,
                _iso_now(),
                game_pk,
            ),
        )
    conn.commit()


def _upsert_players_from_lines(conn: Any, lines: list[PlayerGameLineRow]) -> None:
    if not lines:
        return
    seen: dict[int, str] = {}
    for line in lines:
        name = (line.full_name or "").strip() or f"MLBAM {line.mlbam_id}"
        seen[line.mlbam_id] = name
    rows = [(pid, name) for pid, name in seen.items()]
    sql = """
        insert into players (mlbam_id, full_name)
        values %s
        on conflict (mlbam_id) do update set full_name = excluded.full_name
    """
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, rows, page_size=200)


def replace_player_game_lines(
    conn: Any, game_pk: int, lines: list[PlayerGameLineRow]
) -> int:
    _upsert_players_from_lines(conn, lines)
    fetched_at = _iso_now()
    with conn.cursor() as cur:
        cur.execute("delete from player_game_lines where game_pk = %s", (game_pk,))
        if lines:
            rows = [
                (
                    line.game_pk,
                    line.mlbam_id,
                    line.season,
                    line.game_date,
                    line.team_side,
                    line.mlb_team_id,
                    psycopg2.extras.Json(line.batting) if line.batting else None,
                    psycopg2.extras.Json(line.pitching) if line.pitching else None,
                    line.boxscore_name,
                    fetched_at,
                )
                for line in lines
            ]
            sql = """
                insert into player_game_lines (
                  game_pk, mlbam_id, season, game_date, team_side, mlb_team_id,
                  batting, pitching, boxscore_name, fetched_at
                ) values %s
            """
            psycopg2.extras.execute_values(cur, sql, rows, page_size=200)
    conn.commit()
    return len(lines)
