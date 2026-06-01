"""Match unmapped PT cards to MLB players by name + team (manual crosswalk)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ptlive.sync.crosswalk_fetch import CrosswalkRow
from ptlive.sync.name_match import normalize_match_name, otp_franchise_matches_team_abbrev


@dataclass(frozen=True)
class UnmappedCard:
    card_id: int
    brefid: str
    first_name: str
    last_name: str
    franchise: str | None


@dataclass(frozen=True)
class RosterPlayer:
    mlbam_id: int
    full_name: str
    team_abbreviation: str | None
    name_key: str


def _card_name_key(first: str | None, last: str | None) -> str:
    return normalize_match_name(f"{first or ''} {last or ''}".strip())


def load_roster_players(conn: Any) -> list[RosterPlayer]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select p.mlbam_id, p.full_name, t.abbreviation
            from players p
            join player_roster_status prs on prs.mlbam_id = p.mlbam_id
            join teams t on t.mlb_team_id = prs.mlb_team_id
            """
        )
        rows = cur.fetchall()
    return [
        RosterPlayer(
            mlbam_id=int(mlbam_id),
            full_name=str(full_name or ""),
            team_abbreviation=str(abbrev) if abbrev else None,
            name_key=normalize_match_name(str(full_name or "")),
        )
        for mlbam_id, full_name, abbrev in rows
    ]


def load_cards_missing_crosswalk(
    conn: Any, *, season: int | None = None
) -> list[UnmappedCard]:
    with conn.cursor() as cur:
        cur.execute(
            """
            select distinct on (c.brefid)
              c.card_id, c.brefid, c.first_name, c.last_name, c.franchise
            from pt_cards c
            where c.brefid is not null
              and (%s::int is null or c.season = %s)
              and not exists (
                select 1 from player_id_crosswalk x where x.brefid = c.brefid
              )
            order by c.brefid, c.card_value desc
            """,
            (season, season),
        )
        rows = cur.fetchall()
    return [
        UnmappedCard(
            card_id=int(r[0]),
            brefid=str(r[1]),
            first_name=str(r[2] or ""),
            last_name=str(r[3] or ""),
            franchise=str(r[4]) if r[4] else None,
        )
        for r in rows
    ]


def load_crosswalk_brefs(conn: Any) -> set[str]:
    with conn.cursor() as cur:
        cur.execute("select brefid from player_id_crosswalk")
        return {str(r[0]) for r in cur.fetchall()}


def load_hub_players_by_name(conn: Any) -> dict[str, list[tuple[int, str]]]:
    """All hub players grouped by normalized full name."""
    with conn.cursor() as cur:
        cur.execute("select mlbam_id, full_name from players")
        rows = cur.fetchall()
    by_name: dict[str, list[tuple[int, str]]] = {}
    for mlbam_id, full_name in rows:
        key = normalize_match_name(str(full_name or ""))
        if not key:
            continue
        by_name.setdefault(key, []).append((int(mlbam_id), str(full_name or "")))
    return by_name


def propose_manual_crosswalk_for_live_cards(
    conn: Any,
    *,
    season: int | None = None,
) -> tuple[list[CrosswalkRow], list[str]]:
    cards = load_cards_missing_crosswalk(conn, season=season)
    players = load_roster_players(conn)
    hub_by_name = load_hub_players_by_name(conn)
    existing_brefs = load_crosswalk_brefs(conn)

    by_name: dict[str, list[RosterPlayer]] = {}
    for player in players:
        by_name.setdefault(player.name_key, []).append(player)

    matched: list[CrosswalkRow] = []
    notes: list[str] = []

    for card in cards:
        key = _card_name_key(card.first_name, card.last_name)
        name_hits = by_name.get(key, [])
        if not name_hits:
            hub_hits = hub_by_name.get(key, [])
            if len(hub_hits) == 1:
                mlbam_id, _full = hub_hits[0]
                if card.brefid in existing_brefs:
                    notes.append(f"{card.brefid}: already in crosswalk")
                    continue
                matched.append(
                    CrosswalkRow(
                        brefid=card.brefid,
                        mlbam_id=mlbam_id,
                        name_first=card.first_name or None,
                        name_last=card.last_name or None,
                        source="manual",
                    )
                )
                existing_brefs.add(card.brefid)
                continue
            notes.append(f"{card.brefid}: no roster player for name '{key}'")
            continue

        team_hits = [
            p
            for p in name_hits
            if otp_franchise_matches_team_abbrev(card.franchise, p.team_abbreviation)
        ]
        if not team_hits:
            teams = sorted({p.team_abbreviation or "?" for p in name_hits})
            hub_hits = hub_by_name.get(key, [])
            if len(hub_hits) == 1:
                mlbam_id, _full = hub_hits[0]
                if card.brefid in existing_brefs:
                    notes.append(f"{card.brefid}: already in crosswalk")
                    continue
                matched.append(
                    CrosswalkRow(
                        brefid=card.brefid,
                        mlbam_id=mlbam_id,
                        name_first=card.first_name or None,
                        name_last=card.last_name or None,
                        source="manual",
                    )
                )
                existing_brefs.add(card.brefid)
                continue
            notes.append(
                f"{card.brefid}: name matched {len(name_hits)} roster player(s) "
                f"but none on franchise {card.franchise!r} (teams: {', '.join(teams)})"
            )
            continue
        if len(team_hits) > 1:
            ids = [p.mlbam_id for p in team_hits]
            notes.append(
                f"{card.brefid}: ambiguous after team filter ({len(team_hits)} players: {ids})"
            )
            continue

        player = team_hits[0]
        if card.brefid in existing_brefs:
            notes.append(f"{card.brefid}: already in crosswalk")
            continue

        matched.append(
            CrosswalkRow(
                brefid=card.brefid,
                mlbam_id=player.mlbam_id,
                name_first=card.first_name or None,
                name_last=card.last_name or None,
                source="manual",
            )
        )
        existing_brefs.add(card.brefid)

    return matched, notes


def count_cards_missing_crosswalk(conn: Any, *, season: int | None = None) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            select count(distinct c.brefid) from pt_cards c
            where c.brefid is not null
              and (%s::int is null or c.season = %s)
              and not exists (
                select 1 from player_id_crosswalk x where x.brefid = c.brefid
              )
            """,
            (season, season),
        )
        return int(cur.fetchone()[0])
