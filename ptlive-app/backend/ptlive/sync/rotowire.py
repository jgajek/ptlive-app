"""Parse RotoWire daily CSV, score PP, and store per-slate imports."""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import psycopg2.extras

from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.sync.pt_cards import file_checksum_bytes
from ptlive.sync.rotowire_parse import (
    I_BAT_AB,
    I_BAT_H,
    I_BAT_HR,
    I_PIT_HLD,
    I_PIT_IP,
    I_PIT_K,
    I_PIT_QS,
    I_PIT_SV,
    I_PIT_W,
    _f,
    join_lookup_name,
    projected_batter_pp,
    projected_pitcher_pp_buckets,
    read_rotowire_rows,
    rotowire_franchise,
    row_has_batting,
    row_has_pitching,
)


def _ootp_pitcher_role_code(pitcher_subtype: str | None) -> str:
    s = (pitcher_subtype or "").strip().upper()
    if s == "SP":
        return "11"
    if s in ("RP", "CL"):
        return "12"
    return ""


def validate_rotowire_csv(file_bytes: bytes, *, filename: str = "") -> None:
    _, rows = read_rotowire_rows_from_bytes(file_bytes)
    if not rows:
        label = filename or "CSV"
        raise ValueError(
            f"{label} is empty or not a RotoWire daily export "
            "(expected banner row, header row, then player rows)."
        )


def read_rotowire_rows_from_bytes(file_bytes: bytes) -> tuple[list[str], list[list[str]]]:
    with tempfile.NamedTemporaryFile(suffix=".csv", delete=True) as tmp:
        tmp.write(file_bytes)
        tmp.flush()
        return read_rotowire_rows(Path(tmp.name))


@dataclass(frozen=True)
class ScoredRotowireRow:
    player_name: str
    join_name: str
    rw_pos: str
    rw_team: str
    rw_opp: str
    otp_franchise: str
    card_id: int | None
    brefid: str | None
    has_batting: bool
    has_pitching: bool
    pitcher_role_used: str | None
    pp_bat: float
    pp_sp: float
    pp_rp: float
    proj_ab: float | None
    proj_h: float | None
    proj_hr_bat: float | None
    proj_ip: float | None
    proj_k_pit: float | None
    proj_w: float | None
    proj_sv: float | None
    proj_hld: float | None
    proj_qs: float | None
    raw: dict[str, Any]


def _fetch_pt_cards_lookup(conn: Any, *, season: int) -> dict[tuple[str, str], dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select card_id, brefid, card_value, position_code, pitcher_subtype,
                   franchise, first_name, last_name, is_two_way
            from public.pt_cards
            where season = %s
            """,
            (season,),
        )
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]

    out: dict[tuple[str, str], dict[str, Any]] = {}
    for r in rows:
        fr = (r.get("franchise") or "").strip()
        key = (
            join_lookup_name(f"{r.get('first_name') or ''} {r.get('last_name') or ''}"),
            fr,
        )
        out[key] = r
    return out


def score_rotowire_rows(
    rw_rows: list[list[str]],
    *,
    season: int,
    cards_lookup: dict[tuple[str, str], dict[str, Any]],
) -> list[ScoredRotowireRow]:
    scored: list[ScoredRotowireRow] = []
    for row in rw_rows:
        name = (row[0] or "").strip()
        if not name:
            continue
        pos_rw = (row[1] or "").strip()
        team_rw = (row[2] or "").strip()
        opp = (row[3] or "").strip()
        fr = rotowire_franchise(team_rw)
        join_name = join_lookup_name(name)
        card = cards_lookup.get((join_name, fr))

        live_pitcher_role = ""
        if card:
            live_pitcher_role = _ootp_pitcher_role_code(card.get("pitcher_subtype"))

        has_bat = row_has_batting(row)
        has_pit = row_has_pitching(row)
        role_used: str | None = None
        pp_bat = pp_sp = pp_rp = 0.0

        if has_bat:
            pp_bat, _ = projected_batter_pp(row)

        if has_pit:
            pp_sp, pp_rp, is_sp = projected_pitcher_pp_buckets(
                row, live_pitcher_role=live_pitcher_role
            )
            role_used = "SP" if is_sp else "RP"

        scored.append(
            ScoredRotowireRow(
                player_name=name,
                join_name=join_name,
                rw_pos=pos_rw,
                rw_team=team_rw,
                rw_opp=opp,
                otp_franchise=fr,
                card_id=int(card["card_id"]) if card else None,
                brefid=(card.get("brefid") or "").strip() or None if card else None,
                has_batting=has_bat,
                has_pitching=has_pit,
                pitcher_role_used=role_used,
                pp_bat=round(pp_bat, 4),
                pp_sp=round(pp_sp, 4),
                pp_rp=round(pp_rp, 4),
                proj_ab=_f(row, I_BAT_AB) if has_bat else None,
                proj_h=_f(row, I_BAT_H) if has_bat else None,
                proj_hr_bat=_f(row, I_BAT_HR) if has_bat else None,
                proj_ip=_f(row, I_PIT_IP) if has_pit else None,
                proj_k_pit=_f(row, I_PIT_K) if has_pit else None,
                proj_w=_f(row, I_PIT_W) if has_pit else None,
                proj_sv=_f(row, I_PIT_SV) if has_pit else None,
                proj_hld=_f(row, I_PIT_HLD) if has_pit else None,
                proj_qs=_f(row, I_PIT_QS) if has_pit else None,
                raw={
                    "player_name": name,
                    "rw_pos": pos_rw,
                    "rw_team": team_rw,
                    "rw_opp": opp,
                    "season": season,
                },
            )
        )
    return scored


def _checksum_already_imported(
    cur: Any, *, season: int, slate_date: date, checksum: str
) -> bool:
    cur.execute(
        """
        select 1 from rotowire_imports
        where season = %s
          and slate_date = %s
          and file_checksum = %s
          and superseded_at is null
        limit 1
        """,
        (season, slate_date, checksum),
    )
    return cur.fetchone() is not None


def _supersede_active_slate(
    cur: Any, *, season: int, slate_date: date, new_import_id: str | None = None
) -> int:
    if new_import_id is not None:
        cur.execute(
            """
            update rotowire_imports
            set superseded_at = now(), superseded_by = %s::uuid
            where season = %s
              and slate_date = %s
              and superseded_at is null
              and id <> %s::uuid
            """,
            (new_import_id, season, slate_date, new_import_id),
        )
    else:
        cur.execute(
            """
            update rotowire_imports
            set superseded_at = now()
            where season = %s
              and slate_date = %s
              and superseded_at is null
            """,
            (season, slate_date),
        )
    return cur.rowcount


def _insert_projection_batch(cur: Any, import_id: str, rows: list[ScoredRotowireRow]) -> None:
    values = [
        (
            import_id,
            r.player_name,
            r.join_name,
            r.rw_pos,
            r.rw_team,
            r.rw_opp,
            r.otp_franchise,
            r.card_id,
            r.brefid,
            r.has_batting,
            r.has_pitching,
            r.pitcher_role_used,
            r.pp_bat,
            r.pp_sp,
            r.pp_rp,
            r.proj_ab,
            r.proj_h,
            r.proj_hr_bat,
            r.proj_ip,
            r.proj_k_pit,
            r.proj_w,
            r.proj_sv,
            r.proj_hld,
            r.proj_qs,
            json.dumps(r.raw),
        )
        for r in rows
    ]
    psycopg2.extras.execute_values(
        cur,
        """
        insert into rotowire_projections (
          import_id, player_name, join_name, rw_pos, rw_team, rw_opp, otp_franchise,
          card_id, brefid, has_batting, has_pitching, pitcher_role_used,
          pp_bat, pp_sp, pp_rp,
          proj_ab, proj_h, proj_hr_bat, proj_ip, proj_k_pit, proj_w, proj_sv, proj_hld, proj_qs,
          raw
        ) values %s
        """,
        values,
        page_size=200,
    )


def import_rotowire_upload(
    cfg: AppConfig,
    *,
    slate_date: date,
    file_bytes: bytes,
    filename: str = "mlb-daily-projections-All.csv",
    season: int | None = None,
    force: bool = False,
) -> dict[str, Any]:
    validate_rotowire_csv(file_bytes, filename=filename)
    season = season or cfg.mlb_season
    checksum = file_checksum_bytes(file_bytes)
    _, rw_rows = read_rotowire_rows_from_bytes(file_bytes)
    if not rw_rows:
        raise ValueError("No player rows found in RotoWire CSV.")

    with pg.connection(cfg) as conn:
        cards_lookup = _fetch_pt_cards_lookup(conn, season=season)
        scored = score_rotowire_rows(rw_rows, season=season, cards_lookup=cards_lookup)
        if not scored:
            raise ValueError("No scorable rows in RotoWire CSV.")

        with conn.cursor() as cur:
            if not force and _checksum_already_imported(
                cur, season=season, slate_date=slate_date, checksum=checksum
            ):
                return {
                    "status": "unchanged",
                    "message": "File already imported (same checksum). Use force to re-import.",
                    "season": season,
                    "slate_date": slate_date.isoformat(),
                    "file_checksum": checksum,
                }

            matched = sum(1 for r in scored if r.card_id is not None)
            superseded = _supersede_active_slate(cur, season=season, slate_date=slate_date)
            cur.execute(
                """
                insert into rotowire_imports (
                  season, slate_date, source_path, file_checksum, rows_imported, rows_matched
                ) values (%s, %s, %s, %s, 0, %s)
                returning id
                """,
                (season, slate_date, filename, checksum, matched),
            )
            import_id = str(cur.fetchone()[0])
            _insert_projection_batch(cur, import_id, scored)
            cur.execute(
                """
                update rotowire_imports
                set rows_imported = %s, rows_matched = %s
                where id = %s
                """,
                (len(scored), matched, import_id),
            )
        conn.commit()

    return {
        "status": "success",
        "season": season,
        "slate_date": slate_date.isoformat(),
        "import_id": import_id,
        "file_checksum": checksum,
        "rows_total": len(scored),
        "rows_matched": matched,
        "rows_unmatched": len(scored) - matched,
        "superseded_prior": superseded,
    }
