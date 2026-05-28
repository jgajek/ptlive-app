"""THE BAT X PLAYERID → MLBAM via Chadwick names + active roster (extends Hub crosswalk)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.db.thebatx_crosswalk import TheBatxCrosswalkRow
from ptlive.db import thebatx_crosswalk as thebatx_crosswalk_db
from ptlive.player_names import join_lookup_name
from ptlive.sync.crosswalk_sync import pybaseball_cache_dir
from ptlive.sync.crosswalk_fetch import fetch_unambiguous_chadwick_pairs
from ptlive.sync.manual_crosswalk import RosterPlayer, load_roster_players
from ptlive.sync.name_match import mlb_abbrev_matches


@dataclass(frozen=True)
class TheBatxPlayer:
    thebat_player_id: int
    player_name: str
    team_abbr: str | None


def load_active_thebat_players(conn: Any) -> list[TheBatxPlayer]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select distinct thebat_player_id, player_name, team_abbr
            from (
              select thebat_player_id, player_name, team_abbr
              from thebatx_active_hitter_projections
              union all
              select thebat_player_id, player_name, team_abbr
              from thebatx_active_sp_projections
            ) u
            where thebat_player_id > 0
            order by thebat_player_id
            """
        )
        return [
            TheBatxPlayer(
                thebat_player_id=int(r[0]),
                player_name=str(r[1] or ""),
                team_abbr=str(r[2]).strip() if r[2] else None,
            )
            for r in cur.fetchall()
        ]


def load_manual_overrides(conn: Any) -> list[TheBatxCrosswalkRow]:
    """Hand-entered PLAYERID fixes from thebatx_crosswalk_manual."""
    thebat_by_id = {p.thebat_player_id: p for p in load_active_thebat_players(conn)}
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                select thebat_player_id, mlbam_id, note
                from thebatx_crosswalk_manual
                """
            )
            rows = cur.fetchall()
        except Exception as exc:
            if getattr(exc, "pgcode", None) == "42P01":
                conn.rollback()
                return []
            raise
    mlbam_to_bref = load_mlbam_to_bref(conn)
    out: list[TheBatxCrosswalkRow] = []
    for thebat_id, mlbam_id, note in rows:
        player = thebat_by_id.get(int(thebat_id))
        if not player:
            continue
        out.append(
            TheBatxCrosswalkRow(
                thebat_player_id=int(thebat_id),
                mlbam_id=int(mlbam_id),
                player_name=player.player_name,
                team_abbr=player.team_abbr,
                brefid=mlbam_to_bref.get(int(mlbam_id)),
                source="manual",
            )
        )
    return out


def load_mlbam_to_bref(conn: Any) -> dict[int, str]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select distinct on (mlbam_id) mlbam_id, brefid
            from player_id_crosswalk
            order by mlbam_id, case source when 'chadwick' then 0 else 1 end, brefid
            """
        )
        return {int(mlbam): str(bref) for mlbam, bref in cur.fetchall()}


def load_chadwick_name_index(cfg: AppConfig) -> dict[str, list[tuple[int, str | None]]]:
    """join_lookup_name → [(mlbam_id, team_abbr from roster if known)]."""
    pairs, _, _ = fetch_unambiguous_chadwick_pairs(cache_dir=pybaseball_cache_dir(cfg))
    by_name: dict[str, list[int]] = defaultdict(list)
    for row in pairs:
        key = join_lookup_name(f"{row.name_first or ''} {row.name_last or ''}".strip())
        if key:
            by_name[key].append(row.mlbam_id)
    return {k: [(m, None) for m in v] for k, v in by_name.items()}


def _roster_indexes(
    players: list[RosterPlayer],
) -> tuple[dict[str, list[RosterPlayer]], dict[int, str | None]]:
    by_name: dict[str, list[RosterPlayer]] = defaultdict(list)
    team_by_mlbam: dict[int, str | None] = {}
    for p in players:
        by_name[p.name_key].append(p)
        team_by_mlbam[p.mlbam_id] = p.team_abbreviation
    return by_name, team_by_mlbam


def _filter_by_team(
    candidates: list[tuple[int, str | None]],
    team_abbr: str | None,
    team_by_mlbam: dict[int, str | None],
) -> list[int]:
    if not team_abbr:
        return [m for m, _ in candidates]
    hits: list[int] = []
    for mlbam_id, roster_team in candidates:
        mlb_team = roster_team or team_by_mlbam.get(mlbam_id)
        if mlb_abbrev_matches(team_abbr, mlb_team):
            hits.append(mlbam_id)
    return hits


def _match_player(
    player: TheBatxPlayer,
    *,
    roster_by_name: dict[str, list[RosterPlayer]],
    chadwick_by_name: dict[str, list[tuple[int, str | None]]],
    team_by_mlbam: dict[int, str | None],
) -> tuple[int | None, str | None, list[str]]:
    """Return (mlbam_id, source, notes)."""
    key = join_lookup_name(player.player_name)
    notes: list[str] = []

    roster_hits = roster_by_name.get(key, [])
    if roster_hits:
        team_filtered = [
            p for p in roster_hits if mlb_abbrev_matches(player.team_abbr, p.team_abbreviation)
        ]
        if len(team_filtered) == 1:
            return team_filtered[0].mlbam_id, "roster", notes
        if len(team_filtered) > 1:
            notes.append(f"{player.thebat_player_id}: ambiguous roster ({len(team_filtered)})")
        elif roster_hits and player.team_abbr:
            teams = sorted({p.team_abbreviation or "?" for p in roster_hits})
            notes.append(
                f"{player.thebat_player_id}: roster name hit but team {player.team_abbr!r} "
                f"not in {', '.join(teams)}"
            )

    chadwick_hits = chadwick_by_name.get(key, [])
    if chadwick_hits:
        mlbam_ids = _filter_by_team(chadwick_hits, player.team_abbr, team_by_mlbam)
        if len(mlbam_ids) == 1:
            return mlbam_ids[0], "chadwick", notes
        if len(mlbam_ids) > 1:
            notes.append(
                f"{player.thebat_player_id}: ambiguous chadwick ({len(mlbam_ids)}: {mlbam_ids[:4]})"
            )
        elif chadwick_hits and not key:
            notes.append(f"{player.thebat_player_id}: empty name key")

    if not roster_hits and not chadwick_hits:
        notes.append(f"{player.thebat_player_id}: no name match for '{key}' ({player.player_name})")
    return None, None, notes


def rebuild_thebatx_crosswalk(conn: Any, cfg: AppConfig) -> dict[str, Any]:
    thebat_players = load_active_thebat_players(conn)
    if not thebat_players:
        thebatx_crosswalk_db.replace_all_rows(conn, [])
        summary = thebatx_crosswalk_db.thebatx_crosswalk_summary(conn)
        return {"rows_written": 0, "notes": ["No active THE BAT X projections to map."], **summary}

    roster = load_roster_players(conn)
    roster_by_name, team_by_mlbam = _roster_indexes(roster)
    chadwick_by_name = load_chadwick_name_index(cfg)
    mlbam_to_bref = load_mlbam_to_bref(conn)

    matched: list[TheBatxCrosswalkRow] = []
    all_notes: list[str] = []

    for player in thebat_players:
        mlbam_id, source, notes = _match_player(
            player,
            roster_by_name=roster_by_name,
            chadwick_by_name=chadwick_by_name,
            team_by_mlbam=team_by_mlbam,
        )
        all_notes.extend(notes)
        if mlbam_id is None or source is None:
            continue
        matched.append(
            TheBatxCrosswalkRow(
                thebat_player_id=player.thebat_player_id,
                mlbam_id=mlbam_id,
                player_name=player.player_name,
                team_abbr=player.team_abbr,
                brefid=mlbam_to_bref.get(mlbam_id),
                source=source,
            )
        )

    by_id = {r.thebat_player_id: r for r in matched}
    for manual_row in load_manual_overrides(conn):
        by_id[manual_row.thebat_player_id] = manual_row
    final_rows = list(by_id.values())

    rows_written = thebatx_crosswalk_db.replace_all_rows(conn, final_rows)
    summary = thebatx_crosswalk_db.thebatx_crosswalk_summary(conn)

    manual_count = sum(1 for r in final_rows if r.source == "manual")
    return {
        "rows_written": rows_written,
        "candidates": len(thebat_players),
        "manual_overrides": manual_count,
        "notes": all_notes[:30],
        "unmapped_notes_count": len(all_notes),
        **summary,
    }


def run_refresh_thebatx_crosswalk(cfg: AppConfig | None = None) -> dict[str, Any]:
    cfg = cfg or AppConfig.from_env()
    with pg.connection(cfg) as conn:
        return rebuild_thebatx_crosswalk(conn, cfg)
