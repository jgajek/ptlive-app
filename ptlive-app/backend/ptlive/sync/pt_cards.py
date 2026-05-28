"""Parse and import OOTP pt_card_list.csv into Postgres."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

import psycopg2.extras

from ptlive.config import AppConfig
from ptlive.db import pg

# OOTP export position codes
POSITION_CODE_TO_LABEL: dict[str, str] = {
    "1": "P",
    "2": "C",
    "3": "1B",
    "4": "2B",
    "5": "3B",
    "6": "SS",
    "7": "LF",
    "8": "CF",
    "9": "RF",
    "10": "DH",
    "11": "PH",
    "12": "PR",
}

PITCHER_ROLE_TO_SUBTYPE: dict[str, str] = {
    "11": "SP",
    "12": "RP",
    "13": "CL",
}

OHTANI_BREF_IDS = frozenset({"ohtansh01"})


def tier_name(rating: int) -> str:
    if rating >= 100:
        return "perfect"
    if rating >= 90:
        return "diamond"
    if rating >= 80:
        return "gold"
    if rating >= 70:
        return "silver"
    if rating >= 60:
        return "bronze"
    return "iron"


@dataclass(frozen=True)
class PtCardRow:
    card_id: int
    season: int
    brefid: str | None
    mlbam_id: int | None
    card_value: int
    tier_export: int | None
    tier: str
    position_code: str
    position_label: str
    pitcher_subtype: str | None
    is_two_way: bool
    franchise: str | None
    team_name: str | None
    first_name: str | None
    last_name: str | None
    card_title: str | None
    source_export_date: str | None

    def snapshot_fields(self) -> tuple[Any, ...]:
        return (
            self.brefid,
            self.mlbam_id,
            self.card_value,
            self.tier_export,
            self.tier,
            self.position_code,
            self.position_label,
            self.pitcher_subtype,
            self.is_two_way,
            self.franchise,
            self.team_name,
            self.first_name,
            self.last_name,
            self.card_title,
            self.source_export_date,
        )


def read_pt_card_csv(source: Path | BinaryIO) -> tuple[list[str], list[dict[str, str]]]:
    if isinstance(source, Path):
        raw = source.read_text(encoding="utf-8", errors="replace")
    else:
        data = source.read()
        raw = data.decode("utf-8-sig", errors="replace") if isinstance(data, bytes) else data
    lines = raw.splitlines()
    if not lines:
        return [], []
    if lines[0].startswith("//"):
        lines[0] = lines[0][2:]
    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    return list(reader.fieldnames or []), list(reader)


def is_mlb_live_row(card_title: str, *, season: int) -> bool:
    title = (card_title or "").strip()
    return bool(re.match(rf"^MLB\s+{season}\s+Live\b", title, re.I))


def live_card_rows(rows: list[dict[str, str]], *, season: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in rows:
        title = (r.get("Card Title") or "").strip()
        if not is_mlb_live_row(title, season=season):
            continue
        try:
            rating = int(float(r.get("Card Value") or 0))
        except ValueError:
            rating = 0
        try:
            card_id = int(float(r.get("Card ID") or 0))
        except ValueError:
            continue
        try:
            tier = int(float(r.get("tier") or 0))
        except ValueError:
            tier = 0
        out.append(
            {
                "brefid": (r.get("brefid") or "").strip(),
                "live_rating": rating,
                "tier": tier,
                "card_id": card_id,
                "card_title": title,
                "first_name": (r.get("FirstName") or "").strip(),
                "last_name": (r.get("LastName") or "").strip(),
                "franchise": (r.get("Franchise") or "").strip(),
                "team": (r.get("Team") or "").strip(),
                "position": (r.get("Position") or "").strip(),
                "pitcher_role": (r.get("Pitcher Role") or "").strip(),
            }
        )
    return out


def _parse_export_date(raw: str | None) -> str | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        return None


def position_label(position_code: str) -> str:
    code = (position_code or "").strip()
    return POSITION_CODE_TO_LABEL.get(code, code or "?")


def pitcher_subtype(pitcher_role_code: str) -> str | None:
    code = (pitcher_role_code or "").strip()
    if not code or code == "0":
        return None
    return PITCHER_ROLE_TO_SUBTYPE.get(code)


def compute_two_way_by_bref(cards: list[PtCardRow]) -> dict[str, bool]:
    codes_by_bref: dict[str, set[str]] = {}
    for card in cards:
        if not card.brefid:
            continue
        codes_by_bref.setdefault(card.brefid, set()).add(card.position_code)
    flags: dict[str, bool] = {}
    for bref, codes in codes_by_bref.items():
        has_pitcher = "1" in codes
        has_batter = any(c != "1" for c in codes)
        flags[bref] = bref in OHTANI_BREF_IDS or (has_pitcher and has_batter)
    return flags


def parse_pt_cards_from_csv(source: Path | BinaryIO, *, season: int) -> list[PtCardRow]:
    _, rows = read_pt_card_csv(source)
    live = live_card_rows(rows, season=season)

    export_date_by_card: dict[int, str | None] = {}
    for raw_row in rows:
        title = (raw_row.get("Card Title") or "").strip()
        if not is_mlb_live_row(title, season=season):
            continue
        try:
            card_id = int(float(raw_row.get("Card ID") or 0))
        except ValueError:
            continue
        export_date_by_card[card_id] = _parse_export_date(raw_row.get("date"))

    draft: list[PtCardRow] = []
    for card in live:
        pos_code = str(card.get("position") or "").strip()
        role_code = str(card.get("pitcher_role") or "").strip()
        card_id = int(card["card_id"])
        bref = (card.get("brefid") or "").strip() or None
        draft.append(
            PtCardRow(
                card_id=card_id,
                season=season,
                brefid=bref,
                mlbam_id=None,
                card_value=int(card["live_rating"]),
                tier_export=int(card["tier"]) if card.get("tier") is not None else None,
                tier=tier_name(int(card["live_rating"])),
                position_code=pos_code,
                position_label=position_label(pos_code),
                pitcher_subtype=pitcher_subtype(role_code),
                is_two_way=False,
                franchise=(card.get("franchise") or "").strip() or None,
                team_name=(card.get("team") or "").strip() or None,
                first_name=(card.get("first_name") or "").strip() or None,
                last_name=(card.get("last_name") or "").strip() or None,
                card_title=(card.get("card_title") or "").strip() or None,
                source_export_date=export_date_by_card.get(card_id),
            )
        )

    two_way = compute_two_way_by_bref(draft)
    out: list[PtCardRow] = []
    for card in draft:
        if card.brefid and two_way.get(card.brefid, False):
            card = replace(card, is_two_way=True)
        out.append(card)
    return out


def file_checksum_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _load_current_snapshots(conn: Any, season: int) -> dict[int, tuple[Any, ...]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select card_id, brefid, mlbam_id, card_value, tier_export, tier,
              position_code, position_label, pitcher_subtype, is_two_way,
              franchise, team_name, first_name, last_name, card_title, source_export_date
            from pt_cards where season = %s
            """,
            (season,),
        )
        return {int(row[0]): tuple(row[1:]) for row in cur.fetchall()}


def import_pt_cards_csv(
    cfg: AppConfig,
    *,
    file_bytes: bytes,
    filename: str,
    season: int | None = None,
    force: bool = False,
) -> dict[str, Any]:
    season = season or cfg.mlb_season
    checksum = file_checksum_bytes(file_bytes)
    source_path = filename or "upload.csv"
    source_mtime = datetime.now(timezone.utc)

    with pg.connection(cfg) as conn:
        if not force:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    select 1 from pt_card_imports
                    where season = %s and file_checksum = %s
                    limit 1
                    """,
                    (season, checksum),
                )
                if cur.fetchone():
                    return {
                        "status": "unchanged",
                        "message": "This file was already imported (same checksum). Use force=true to re-import.",
                        "season": season,
                        "file_checksum": checksum,
                    }

        cards = parse_pt_cards_from_csv(io.BytesIO(file_bytes), season=season)
        if not cards:
            raise ValueError(f"No MLB {season} Live cards found in CSV.")

        existing = _load_current_snapshots(conn, season)
        now = datetime.now(timezone.utc).isoformat()

        with conn.cursor() as cur:
            cur.execute(
                """
                insert into pt_card_imports (season, source_path, file_checksum, source_mtime)
                values (%s, %s, %s, %s)
                returning id
                """,
                (season, source_path, checksum, source_mtime),
            )
            import_id = str(cur.fetchone()[0])

        added = updated = unchanged = 0
        history_rows: list[tuple[Any, ...]] = []
        upsert_rows: list[tuple[Any, ...]] = []

        for card in cards:
            snap = card.snapshot_fields()
            prev = existing.get(card.card_id)
            if prev is None:
                added += 1
                history_rows.append((import_id, now, card.card_id, card.season, *snap))
            elif snap != prev:
                updated += 1
                history_rows.append((import_id, now, card.card_id, card.season, *snap))
            else:
                unchanged += 1
                continue

            upsert_rows.append(
                (
                    card.card_id,
                    card.season,
                    card.brefid,
                    card.mlbam_id,
                    card.card_value,
                    card.tier_export,
                    card.tier,
                    card.position_code,
                    card.position_label,
                    card.pitcher_subtype,
                    card.is_two_way,
                    card.franchise,
                    card.team_name,
                    card.first_name,
                    card.last_name,
                    card.card_title,
                    card.source_export_date,
                    import_id,
                    now,
                )
            )

        with conn.cursor() as cur:
            if history_rows:
                psycopg2.extras.execute_values(
                    cur,
                    """
                    insert into pt_card_history (
                      import_id, valid_from, card_id, season, brefid, mlbam_id,
                      card_value, tier_export, tier, position_code, position_label,
                      pitcher_subtype, is_two_way, franchise, team_name,
                      first_name, last_name, card_title, source_export_date
                    ) values %s
                    """,
                    history_rows,
                    page_size=200,
                )
            if upsert_rows:
                psycopg2.extras.execute_values(
                    cur,
                    """
                    insert into pt_cards (
                      card_id, season, brefid, mlbam_id, card_value, tier_export, tier,
                      position_code, position_label, pitcher_subtype, is_two_way,
                      franchise, team_name, first_name, last_name, card_title,
                      source_export_date, last_import_id, updated_at
                    ) values %s
                    on conflict (card_id) do update set
                      season = excluded.season,
                      brefid = excluded.brefid,
                      card_value = excluded.card_value,
                      tier_export = excluded.tier_export,
                      tier = excluded.tier,
                      position_code = excluded.position_code,
                      position_label = excluded.position_label,
                      pitcher_subtype = excluded.pitcher_subtype,
                      is_two_way = excluded.is_two_way,
                      franchise = excluded.franchise,
                      team_name = excluded.team_name,
                      first_name = excluded.first_name,
                      last_name = excluded.last_name,
                      card_title = excluded.card_title,
                      source_export_date = excluded.source_export_date,
                      last_import_id = excluded.last_import_id,
                      updated_at = excluded.updated_at
                    """,
                    upsert_rows,
                    page_size=200,
                )
            cur.execute(
                """
                update pt_card_imports set
                  cards_seen = %s, cards_added = %s, cards_updated = %s, cards_unchanged = %s
                where id = %s
                """,
                (len(cards), added, updated, unchanged, import_id),
            )
        conn.commit()

    return {
        "status": "success",
        "season": season,
        "import_id": import_id,
        "file_checksum": checksum,
        "counts": {
            "seen": len(cards),
            "added": added,
            "updated": updated,
            "unchanged": unchanged,
        },
    }
