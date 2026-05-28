"""Parse and import THE BAT X hitter / SP projection CSV exports."""

from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, BinaryIO, Literal

import psycopg2.extras

from ptlive.config import AppConfig
from ptlive.db import pg
from ptlive.sync.pt_cards import file_checksum_bytes

ProjectionRole = Literal["hitter", "sp"]

# Column sets for upload role validation (THE BAT X export headers).
_HITTER_MARKERS = frozenset(
    {"NAME", "OPP_TM", "PA", "IPL", "HR_DEPENDENCE", "PAVSSP", "PITCHER"},
)
_SP_MARKERS = frozenset(
    {"SCHEDULE_ID", "IP", "OUTS", "CNERA", "BPC", "PPC", "MPC", "QS", "CGSH"},
)
_MIN_SCHEDULE_ID = 100_000


def read_thebatx_csv(source: BinaryIO | bytes) -> list[dict[str, str]]:
    if isinstance(source, bytes):
        raw = source.decode("utf-8-sig", errors="replace")
    else:
        data = source.read()
        raw = data.decode("utf-8-sig", errors="replace") if isinstance(data, bytes) else data
    lines = raw.splitlines()
    if not lines:
        return []
    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    return [dict(r) for r in reader]


def csv_fieldnames(file_bytes: bytes) -> set[str]:
    raw = file_bytes.decode("utf-8-sig", errors="replace")
    lines = raw.splitlines()
    if not lines:
        return set()
    reader = csv.DictReader(io.StringIO(lines[0] + "\n" + (lines[1] if len(lines) > 1 else "")))
    return {h.strip() for h in (reader.fieldnames or []) if h}


def validate_csv_role(file_bytes: bytes, expected: ProjectionRole, *, filename: str = "") -> None:
    """Reject hitter/SP files swapped in the wrong upload slot."""
    headers = csv_fieldnames(file_bytes)
    if not headers:
        raise ValueError(f"{filename or 'CSV'} is empty or has no header row.")

    hitter_hits = len(headers & _HITTER_MARKERS)
    sp_hits = len(headers & _SP_MARKERS)
    has_name = "NAME" in headers
    has_player_col = "PLAYER" in headers
    has_schedule = "SCHEDULE_ID" in headers
    has_ip = "IP" in headers

    label = filename or "uploaded file"

    if expected == "hitter":
        if has_schedule and has_ip and not has_name:
            raise ValueError(
                f"{label} looks like a pitcher/SP export (has SCHEDULE_ID, IP). "
                "Upload it as Starter SP CSV, not Hitter CSV."
            )
        if sp_hits >= 4 and hitter_hits < 2:
            raise ValueError(
                f"{label} looks like a pitcher/SP export (columns: {', '.join(sorted(headers & _SP_MARKERS))}). "
                "Use the hitter projection download for the Hitter CSV slot."
            )
        if not has_name and has_player_col and has_schedule:
            raise ValueError(
                f"{label} looks like a pitcher/SP export (PLAYER + SCHEDULE_ID, no NAME). "
                "Upload it as Starter SP CSV."
            )
    else:
        if has_name and not has_player_col and not has_schedule:
            raise ValueError(
                f"{label} looks like a hitter export (NAME without SCHEDULE_ID). "
                "Upload it as Hitter CSV, not Starter SP CSV."
            )
        if hitter_hits >= 4 and sp_hits < 2 and not has_ip:
            raise ValueError(
                f"{label} looks like a hitter export (columns: {', '.join(sorted(headers & _HITTER_MARKERS))}). "
                "Use the pitcher/SP projection download for the Starter SP CSV slot."
            )
        if has_name and not has_schedule and "OPP_TM" in headers:
            raise ValueError(
                f"{label} looks like a hitter export (NAME, OPP_TM). "
                "Upload it as Hitter CSV, not Starter SP CSV."
            )


def _strip(val: str | None) -> str:
    return (val or "").strip()


def parse_bool(val: str | None) -> bool | None:
    s = _strip(val).lower()
    if not s or s in ("-", "--"):
        return None
    if s in ("true", "1", "yes", "y", "t"):
        return True
    if s in ("false", "0", "no", "n", "f"):
        return False
    return None


def parse_int(val: str | None) -> int | None:
    s = _strip(val).replace(",", "")
    if not s or s in ("-", "--"):
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def parse_float(val: str | None) -> float | None:
    s = _strip(val).replace(",", "").replace("%", "")
    if not s or s in ("-", "--"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def normalize_slate_key(val: str | None) -> str:
    s = _strip(val)
    return s if s else "--"


def parse_game_seq(val: str | None) -> int:
    n = parse_int(val)
    if n is None:
        return 0
    return max(0, min(n, 9))


def parse_schedule_id(val: str | None) -> int:
    n = parse_int(val)
    return int(n) if n is not None else 0


@dataclass(frozen=True)
class SlateGroupKey:
    slate_key: str
    schedule_id: int | None  # None for hitter-only imports


@dataclass(frozen=True)
class HitterProjectionRow:
    thebat_player_id: int
    game_seq: int
    player_name: str
    hand: str | None
    team_abbr: str | None
    opp_team_abbr: str | None
    salary: int | None
    positions: str | None
    lineup_pos: int | None
    in_projected_lineup: bool | None
    fpts: float | None
    pa: float | None
    ab: float | None
    h: float | None
    hr: float | None
    r: float | None
    rbi: float | None
    sb: float | None
    bb: float | None
    k: float | None
    woba: float | None
    cnwoba: float | None
    floor: float | None
    ceiling: float | None
    pown: float | None
    raw: dict[str, Any]


@dataclass(frozen=True)
class SpProjectionRow:
    thebat_player_id: int
    schedule_id: int
    player_name: str
    hand: str | None
    team_abbr: str | None
    opp_team_abbr: str | None
    salary: int | None
    ip: float | None
    outs: float | None
    era: float | None
    cnera: float | None
    k: float | None
    bb: float | None
    h: float | None
    hr: float | None
    er: float | None
    w: float | None
    l: float | None
    qs: float | None
    cg: float | None
    fpts: float | None
    floor: float | None
    ceiling: float | None
    pown: float | None
    raw: dict[str, Any]


def _raw_row(row: dict[str, str]) -> dict[str, Any]:
    return {k: (v if v != "" else None) for k, v in row.items()}


def _is_column_index_legend_row(row: dict[str, str]) -> bool:
    """Trailing row like PLAYERID=0, PLAYER=1, TEAM=4 … (column index legend)."""
    pid = parse_int(row.get("PLAYERID"))
    if pid != 0:
        return False
    name = _strip(row.get("PLAYER")) or _strip(row.get("NAME"))
    if name != "1":
        return False
    team = _strip(row.get("TEAM")) or _strip(row.get("TM"))
    return team == "4" or parse_int(team) == 4


def should_skip_row(row: dict[str, str], role: ProjectionRole) -> str | None:
    """Return skip reason, or None if row is valid."""
    if _is_column_index_legend_row(row):
        return "column_index_legend"
    pid = parse_int(row.get("PLAYERID"))
    if pid is None or pid <= 0:
        return "invalid_player_id"
    name = _strip(row.get("PLAYER")) or _strip(row.get("NAME"))
    if not name:
        return "missing_name"
    if name.isdigit() and len(name) <= 2:
        return "numeric_name"
    if role == "hitter":
        if "PA" not in row and "IPL" not in row and "FPTS" not in row:
            return "missing_hitter_columns"
    else:
        sid = parse_schedule_id(row.get("SCHEDULE_ID"))
        if sid < _MIN_SCHEDULE_ID:
            return "invalid_schedule_id"
        pos = _strip(row.get("POS")).upper()
        if pos and pos not in ("SP", "P"):
            return "not_sp_position"
        ip = parse_float(row.get("IP"))
        if ip is not None and (ip <= 0 or ip > 9):
            return "invalid_ip"
    return None


def parse_hitter_rows(rows: list[dict[str, str]]) -> tuple[list[HitterProjectionRow], int]:
    out: list[HitterProjectionRow] = []
    skipped = 0
    for row in rows:
        if should_skip_row(row, "hitter"):
            skipped += 1
            continue
        pid = parse_int(row.get("PLAYERID"))
        assert pid is not None and pid > 0
        name = _strip(row.get("NAME")) or _strip(row.get("PLAYER")) or f"player_{pid}"
        out.append(
            HitterProjectionRow(
                thebat_player_id=pid,
                game_seq=parse_game_seq(row.get("2H")),
                player_name=name,
                hand=_strip(row.get("HAND")) or None,
                team_abbr=_strip(row.get("TEAM")) or None,
                opp_team_abbr=_strip(row.get("OPP_TM")) or None,
                salary=parse_int(row.get("SALARY")),
                positions=_strip(row.get("POS")) or None,
                lineup_pos=parse_int(row.get("LP")),
                in_projected_lineup=parse_bool(row.get("IPL")),
                fpts=parse_float(row.get("FPTS")),
                pa=parse_float(row.get("PA")),
                ab=parse_float(row.get("AB")),
                h=parse_float(row.get("H")),
                hr=parse_float(row.get("HR")),
                r=parse_float(row.get("R")),
                rbi=parse_float(row.get("RBI")),
                sb=parse_float(row.get("SB")),
                bb=parse_float(row.get("BB")),
                k=parse_float(row.get("K")),
                woba=parse_float(row.get("WOBA")),
                cnwoba=parse_float(row.get("CNWOBA")),
                floor=parse_float(row.get("FLOOR")),
                ceiling=parse_float(row.get("CEILING")),
                pown=parse_float(row.get("POWN")),
                raw=_raw_row(row),
            )
        )
    return out, skipped


def parse_sp_rows(rows: list[dict[str, str]]) -> tuple[list[SpProjectionRow], int]:
    out: list[SpProjectionRow] = []
    skipped = 0
    for row in rows:
        if should_skip_row(row, "sp"):
            skipped += 1
            continue
        pid = parse_int(row.get("PLAYERID"))
        assert pid is not None and pid > 0
        name = _strip(row.get("PLAYER")) or _strip(row.get("NAME")) or f"player_{pid}"
        out.append(
            SpProjectionRow(
                thebat_player_id=pid,
                schedule_id=parse_schedule_id(row.get("SCHEDULE_ID")),
                player_name=name,
                hand=_strip(row.get("HAND")) or None,
                team_abbr=_strip(row.get("TEAM")) or _strip(row.get("TM")) or None,
                opp_team_abbr=_strip(row.get("OPP")) or _strip(row.get("OPP_TM")) or None,
                salary=parse_int(row.get("SALARY")),
                ip=parse_float(row.get("IP")),
                outs=parse_float(row.get("OUTS")),
                era=parse_float(row.get("ERA")),
                cnera=parse_float(row.get("CNERA")),
                k=parse_float(row.get("K")),
                bb=parse_float(row.get("BB")),
                h=parse_float(row.get("H")),
                hr=parse_float(row.get("HR")),
                er=parse_float(row.get("ER")),
                w=parse_float(row.get("W")),
                l=parse_float(row.get("L")),
                qs=parse_float(row.get("QS")),
                cg=parse_float(row.get("CG")),
                fpts=parse_float(row.get("FPTS")),
                floor=parse_float(row.get("FLOOR")),
                ceiling=parse_float(row.get("CEILING")),
                pown=parse_float(row.get("POWN")),
                raw=_raw_row(row),
            )
        )
    return out, skipped


def group_hitter_rows(
    rows: list[HitterProjectionRow],
    raw_by_player: dict[tuple[int, int], dict[str, str]],
) -> dict[SlateGroupKey, list[HitterProjectionRow]]:
    """Group hitter rows by SLATE column (from raw CSV)."""
    groups: dict[SlateGroupKey, list[HitterProjectionRow]] = defaultdict(list)
    for row in rows:
        raw = raw_by_player.get((row.thebat_player_id, row.game_seq), {})
        slate_key = normalize_slate_key(raw.get("SLATE"))
        groups[SlateGroupKey(slate_key=slate_key, schedule_id=None)].append(row)
    return dict(groups)


def group_sp_rows(
    rows: list[SpProjectionRow],
    raw_by_player: dict[tuple[int, int], dict[str, str]],
) -> dict[SlateGroupKey, list[SpProjectionRow]]:
    groups: dict[SlateGroupKey, list[SpProjectionRow]] = defaultdict(list)
    for row in rows:
        raw = raw_by_player.get((row.thebat_player_id, row.schedule_id), {})
        slate_key = normalize_slate_key(raw.get("SLATE"))
        groups[SlateGroupKey(slate_key=slate_key, schedule_id=row.schedule_id)].append(row)
    return dict(groups)


def _checksum_already_imported(
    cur: Any,
    *,
    season: int,
    role: ProjectionRole,
    checksum: str,
) -> bool:
    cur.execute(
        """
        select 1 from thebatx_imports
        where season = %s and projection_role = %s and file_checksum = %s
        limit 1
        """,
        (season, role, checksum),
    )
    return cur.fetchone() is not None


def _supersede_active_slot(
    cur: Any,
    *,
    season: int,
    slate_date: date,
    role: ProjectionRole,
    slate_key: str,
    schedule_id: int | None,
    new_import_id: str,
) -> int:
    cur.execute(
        """
        update thebatx_imports
        set superseded_at = now(), superseded_by = %s::uuid
        where season = %s
          and slate_date = %s
          and projection_role = %s
          and slate_key = %s
          and schedule_id is not distinct from %s
          and superseded_at is null
          and id <> %s::uuid
        """,
        (
            new_import_id,
            season,
            slate_date,
            role,
            slate_key,
            schedule_id,
            new_import_id,
        ),
    )
    return cur.rowcount


def _insert_hitter_batch(
    cur: Any,
    import_id: str,
    rows: list[HitterProjectionRow],
) -> None:
    values = [
        (
            import_id,
            r.thebat_player_id,
            r.game_seq,
            r.player_name,
            r.hand,
            r.team_abbr,
            r.opp_team_abbr,
            r.salary,
            r.positions,
            r.lineup_pos,
            r.in_projected_lineup,
            r.fpts,
            r.pa,
            r.ab,
            r.h,
            r.hr,
            r.r,
            r.rbi,
            r.sb,
            r.bb,
            r.k,
            r.woba,
            r.cnwoba,
            r.floor,
            r.ceiling,
            r.pown,
            json.dumps(r.raw),
        )
        for r in rows
    ]
    psycopg2.extras.execute_values(
        cur,
        """
        insert into thebatx_hitter_projections (
          import_id, thebat_player_id, game_seq, player_name, hand, team_abbr,
          opp_team_abbr, salary, positions, lineup_pos, in_projected_lineup,
          fpts, pa, ab, h, hr, r, rbi, sb, bb, k, woba, cnwoba, floor, ceiling,
          pown, raw
        ) values %s
        """,
        values,
        page_size=200,
    )


def _insert_sp_batch(cur: Any, import_id: str, rows: list[SpProjectionRow]) -> None:
    values = [
        (
            import_id,
            r.thebat_player_id,
            r.schedule_id,
            r.player_name,
            r.hand,
            r.team_abbr,
            r.opp_team_abbr,
            r.salary,
            r.ip,
            r.outs,
            r.era,
            r.cnera,
            r.k,
            r.bb,
            r.h,
            r.hr,
            r.er,
            r.w,
            r.l,
            r.qs,
            r.cg,
            r.fpts,
            r.floor,
            r.ceiling,
            r.pown,
            json.dumps(r.raw),
        )
        for r in rows
    ]
    psycopg2.extras.execute_values(
        cur,
        """
        insert into thebatx_sp_projections (
          import_id, thebat_player_id, schedule_id, player_name, hand, team_abbr,
          opp_team_abbr, salary, ip, outs, era, cnera, k, bb, h, hr, er, w, l,
          qs, cg, fpts, floor, ceiling, pown, raw
        ) values %s
        """,
        values,
        page_size=200,
    )


def _import_hitter_file(
    conn: Any,
    *,
    season: int,
    slate_date: date,
    file_bytes: bytes,
    filename: str,
    force: bool,
) -> dict[str, Any]:
    validate_csv_role(file_bytes, "hitter", filename=filename)
    checksum = file_checksum_bytes(file_bytes)
    raw_rows = read_thebatx_csv(file_bytes)
    if not raw_rows:
        raise ValueError("Hitter CSV is empty or unreadable.")
    parsed, rows_skipped = parse_hitter_rows(raw_rows)
    if not parsed:
        raise ValueError(
            "No valid hitter rows in CSV "
            f"({rows_skipped} row(s) skipped as invalid or non-hitter)."
        )

    raw_by_player = {
        (parse_int(r.get("PLAYERID")) or 0, parse_game_seq(r.get("2H"))): r for r in raw_rows
    }
    groups = group_hitter_rows(parsed, raw_by_player)

    with conn.cursor() as cur:
        if not force and _checksum_already_imported(cur, season=season, role="hitter", checksum=checksum):
            return {
                "role": "hitter",
                "status": "unchanged",
                "message": "Hitter file already imported (same checksum). Use force to re-import.",
                "file_checksum": checksum,
            }

        import_results: list[dict[str, Any]] = []
        for key, batch in groups.items():
            cur.execute(
                """
                insert into thebatx_imports (
                  season, projection_role, slate_date, slate_key, schedule_id,
                  source_path, file_checksum, rows_imported
                ) values (%s, 'hitter', %s, %s, null, %s, %s, 0)
                returning id
                """,
                (season, slate_date, key.slate_key, filename, checksum),
            )
            import_id = str(cur.fetchone()[0])
            superseded = _supersede_active_slot(
                cur,
                season=season,
                slate_date=slate_date,
                role="hitter",
                slate_key=key.slate_key,
                schedule_id=None,
                new_import_id=import_id,
            )
            _insert_hitter_batch(cur, import_id, batch)
            cur.execute(
                "update thebatx_imports set rows_imported = %s where id = %s",
                (len(batch), import_id),
            )
            import_results.append(
                {
                    "import_id": import_id,
                    "slate_key": key.slate_key,
                    "rows": len(batch),
                    "superseded_prior": superseded,
                }
            )

    return {
        "role": "hitter",
        "status": "success",
        "file_checksum": checksum,
        "slate_date": slate_date.isoformat(),
        "imports": import_results,
        "rows_total": len(parsed),
        "rows_skipped": rows_skipped,
    }


def _import_sp_file(
    conn: Any,
    *,
    season: int,
    slate_date: date,
    file_bytes: bytes,
    filename: str,
    force: bool,
) -> dict[str, Any]:
    validate_csv_role(file_bytes, "sp", filename=filename)
    checksum = file_checksum_bytes(file_bytes)
    raw_rows = read_thebatx_csv(file_bytes)
    if not raw_rows:
        raise ValueError("Starter CSV is empty or unreadable.")
    parsed, rows_skipped = parse_sp_rows(raw_rows)
    if not parsed:
        raise ValueError(
            "No valid SP rows in CSV "
            f"({rows_skipped} row(s) skipped as invalid, legend, or non-SP)."
        )

    raw_by_player = {
        (parse_int(r.get("PLAYERID")) or 0, parse_schedule_id(r.get("SCHEDULE_ID"))): r
        for r in raw_rows
    }
    groups = group_sp_rows(parsed, raw_by_player)

    with conn.cursor() as cur:
        if not force and _checksum_already_imported(cur, season=season, role="sp", checksum=checksum):
            return {
                "role": "sp",
                "status": "unchanged",
                "message": "Starter file already imported (same checksum). Use force to re-import.",
                "file_checksum": checksum,
            }

        import_results: list[dict[str, Any]] = []
        for key, batch in groups.items():
            cur.execute(
                """
                insert into thebatx_imports (
                  season, projection_role, slate_date, slate_key, schedule_id,
                  source_path, file_checksum, rows_imported
                ) values (%s, 'sp', %s, %s, %s, %s, %s, 0)
                returning id
                """,
                (season, slate_date, key.slate_key, key.schedule_id, filename, checksum),
            )
            import_id = str(cur.fetchone()[0])
            superseded = _supersede_active_slot(
                cur,
                season=season,
                slate_date=slate_date,
                role="sp",
                slate_key=key.slate_key,
                schedule_id=key.schedule_id,
                new_import_id=import_id,
            )
            _insert_sp_batch(cur, import_id, batch)
            cur.execute(
                "update thebatx_imports set rows_imported = %s where id = %s",
                (len(batch), import_id),
            )
            import_results.append(
                {
                    "import_id": import_id,
                    "slate_key": key.slate_key,
                    "schedule_id": key.schedule_id,
                    "rows": len(batch),
                    "superseded_prior": superseded,
                }
            )

    return {
        "role": "sp",
        "status": "success",
        "file_checksum": checksum,
        "slate_date": slate_date.isoformat(),
        "imports": import_results,
        "rows_total": len(parsed),
        "rows_skipped": rows_skipped,
    }


def purge_superseded_thebatx_imports(cfg: AppConfig) -> dict[str, int]:
    """Delete superseded import batches and their projection rows (CASCADE)."""
    with pg.connection(cfg) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                delete from thebatx_imports
                where superseded_at is not null
                returning projection_role
                """
            )
            deleted = cur.fetchall()
        conn.commit()
    by_role: dict[str, int] = {"hitter": 0, "sp": 0}
    for (role,) in deleted:
        by_role[str(role)] = by_role.get(str(role), 0) + 1
    return {"imports_deleted": len(deleted), "by_role": by_role}


def purge_junk_thebatx_imports(cfg: AppConfig) -> dict[str, int]:
    """Remove active import batches that only contain filtered junk rows."""
    with pg.connection(cfg) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                delete from thebatx_imports i
                where i.superseded_at is null
                  and (
                    i.projection_role = 'sp'
                    and (
                      i.schedule_id is null
                      or i.schedule_id < %s
                      or i.slate_key ~ '^[0-9]+$'
                    )
                  )
                returning id
                """,
                (_MIN_SCHEDULE_ID,),
            )
            slot_deleted = len(cur.fetchall())
            cur.execute(
                """
                delete from thebatx_imports i
                where i.superseded_at is null
                  and exists (
                    select 1 from thebatx_sp_projections p
                    where p.import_id = i.id and p.thebat_player_id <= 0
                  )
                returning id
                """
            )
            junk_deleted = len(cur.fetchall())
        conn.commit()
    return {"junk_slot_imports": slot_deleted, "junk_player_imports": junk_deleted}


def import_thebatx_upload(
    cfg: AppConfig,
    *,
    slate_date: date,
    hitter_bytes: bytes | None = None,
    hitter_filename: str | None = None,
    sp_bytes: bytes | None = None,
    sp_filename: str | None = None,
    season: int | None = None,
    force: bool = False,
) -> dict[str, Any]:
    if not hitter_bytes and not sp_bytes:
        raise ValueError("Upload at least one CSV (hitters and/or starters).")

    season = season or cfg.mlb_season
    results: dict[str, Any] = {
        "status": "success",
        "season": season,
        "slate_date": slate_date.isoformat(),
        "files": [],
    }

    with pg.connection(cfg) as conn:
        if hitter_bytes:
            hit = _import_hitter_file(
                conn,
                season=season,
                slate_date=slate_date,
                file_bytes=hitter_bytes,
                filename=hitter_filename or "hitters.csv",
                force=force,
            )
            results["files"].append(hit)
            if hit.get("status") == "unchanged":
                results["status"] = "unchanged"

        if sp_bytes:
            sp = _import_sp_file(
                conn,
                season=season,
                slate_date=slate_date,
                file_bytes=sp_bytes,
                filename=sp_filename or "starters.csv",
                force=force,
            )
            results["files"].append(sp)
            if sp.get("status") == "unchanged" and results["status"] == "success":
                results["status"] = "unchanged"
            elif sp.get("status") == "unchanged" and results["status"] == "unchanged":
                pass
            elif sp.get("status") == "success":
                if results["status"] == "unchanged":
                    results["status"] = "partial"
                else:
                    results["status"] = "success"

        statuses = [f.get("status") for f in results["files"]]
        if all(s == "unchanged" for s in statuses):
            results["status"] = "unchanged"
            results["message"] = (
                "All uploaded files were already imported (same checksum). Use force to re-import."
            )
        elif "unchanged" in statuses and "success" in statuses:
            results["status"] = "partial"
            results["message"] = "Some files were skipped (duplicate checksum); others imported."

        if results["status"] in ("success", "partial"):
            from ptlive.sync.thebatx_crosswalk_sync import rebuild_thebatx_crosswalk

            xw = rebuild_thebatx_crosswalk(conn, cfg)
            results["crosswalk"] = {
                "mapped": xw.get("mapped"),
                "unmapped": xw.get("unmapped"),
                "with_pt_card": xw.get("with_pt_card"),
                "candidates": xw.get("candidates"),
            }
            if xw.get("unmapped"):
                sample = [n for n in (xw.get("notes") or []) if "no name match" in n][:3]
                if sample:
                    results["crosswalk"]["unmapped_notes"] = sample

        conn.commit()

    return results
