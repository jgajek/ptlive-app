"""Fetch teams, rosters, player bios, and transactions from the MLB Stats API."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from ptlive.mlb_api import MlbStatsClient, primary_position_abbrev

INJURED_STATUS_CODES = frozenset({"D7", "D10", "D15", "D60"})


@dataclass(frozen=True)
class TeamRow:
    mlb_team_id: int
    abbreviation: str
    name: str
    team_name: str | None
    location_name: str | None
    team_code: str | None
    file_code: str | None
    league_id: int | None
    division_id: int | None
    season: int


@dataclass(frozen=True)
class RosterRow:
    mlbam_id: int
    full_name: str
    mlb_team_id: int
    jersey_number: str | None
    roster_position_abbr: str | None
    roster_status_code: str
    roster_status_description: str | None
    injury_note: str | None
    is_on_injured_list: bool
    is_on_active_roster: bool


@dataclass(frozen=True)
class PlayerBioRow:
    mlbam_id: int
    full_name: str
    first_name: str | None
    last_name: str | None
    use_name: str | None
    birth_date: str | None
    height: str | None
    weight_pounds: int | None
    primary_position_abbr: str | None
    bat_side: str | None
    pitch_hand: str | None
    primary_number: str | None
    name_slug: str | None
    mlb_debut_date: str | None
    is_active: bool | None
    status_date: str | None


@dataclass(frozen=True)
class TransactionRow:
    transaction_id: int
    mlbam_id: int | None
    transaction_date: str
    effective_date: str | None
    resolution_date: str | None
    type_code: str
    type_desc: str | None
    description: str
    from_team_id: int | None
    to_team_id: int | None


def _team_row(t: dict[str, Any], season: int) -> TeamRow:
    league = t.get("league") or {}
    division = t.get("division") or {}
    return TeamRow(
        mlb_team_id=int(t["id"]),
        abbreviation=str(t.get("abbreviation") or ""),
        name=str(t.get("name") or ""),
        team_name=t.get("teamName"),
        location_name=t.get("locationName"),
        team_code=t.get("teamCode"),
        file_code=t.get("fileCode"),
        league_id=int(league["id"]) if league.get("id") is not None else None,
        division_id=int(division["id"]) if division.get("id") is not None else None,
        season=season,
    )


def _roster_entry(
    entry: dict[str, Any],
    *,
    mlb_team_id: int,
    is_on_active_roster: bool,
) -> RosterRow:
    person = entry.get("person") or {}
    status = entry.get("status") or {}
    pos = entry.get("position") or {}
    code = str(status.get("code") or "")
    return RosterRow(
        mlbam_id=int(person["id"]),
        full_name=str(person.get("fullName") or ""),
        mlb_team_id=mlb_team_id,
        jersey_number=entry.get("jerseyNumber"),
        roster_position_abbr=pos.get("abbreviation"),
        roster_status_code=code,
        roster_status_description=status.get("description"),
        injury_note=(entry.get("note") or None) or None,
        is_on_injured_list=code in INJURED_STATUS_CODES,
        is_on_active_roster=is_on_active_roster,
    )


def fetch_teams(client: MlbStatsClient, *, season: int) -> list[TeamRow]:
    data = client.get_json(
        "/teams",
        {"sportId": 1, "season": season},
        use_disk_cache=False,
    )
    return [_team_row(t, season) for t in data.get("teams") or []]


def fetch_rosters(
    client: MlbStatsClient,
    *,
    season: int,
    teams: list[TeamRow],
) -> list[RosterRow]:
    """40-man roster per team; mark active flag from 26-man roster when present."""
    active_ids: dict[int, set[int]] = {}
    for team in teams:
        active = client.get_json(
            f"/teams/{team.mlb_team_id}/roster",
            {"rosterType": "active", "season": season},
            use_disk_cache=False,
        )
        active_ids[team.mlb_team_id] = {
            int((e.get("person") or {})["id"])
            for e in active.get("roster") or []
            if (e.get("person") or {}).get("id") is not None
        }

    rows: list[RosterRow] = []
    for team in teams:
        data = client.get_json(
            f"/teams/{team.mlb_team_id}/roster",
            {"rosterType": "40Man", "season": season},
            use_disk_cache=False,
        )
        act = active_ids.get(team.mlb_team_id, set())
        for entry in data.get("roster") or []:
            person = entry.get("person") or {}
            if not person.get("id"):
                continue
            pid = int(person["id"])
            rows.append(
                _roster_entry(
                    entry,
                    mlb_team_id=team.mlb_team_id,
                    is_on_active_roster=pid in act,
                )
            )
    # Same player can appear twice in one team's 40-man payload.
    by_id: dict[int, RosterRow] = {}
    for r in rows:
        by_id[r.mlbam_id] = r
    return list(by_id.values())


def fetch_player_bios(
    client: MlbStatsClient,
    person_ids: list[int],
    *,
    chunk_size: int = 50,
) -> list[PlayerBioRow]:
    out: list[PlayerBioRow] = []
    unique = sorted(set(person_ids))
    for i in range(0, len(unique), chunk_size):
        chunk = unique[i : i + chunk_size]
        payload = client.get_json(
            "/people",
            {
                "personIds": ",".join(str(x) for x in chunk),
                "hydrate": "rosterEntries",
            },
            use_disk_cache=False,
        )
        for person in payload.get("people") or []:
            status_date = None
            for re in person.get("rosterEntries") or []:
                if re.get("statusDate"):
                    status_date = re["statusDate"]
                    break
            bat = (person.get("batSide") or {}).get("code")
            pit = (person.get("pitchHand") or {}).get("code")
            weight_raw = person.get("weight")
            weight_pounds: int | None
            if weight_raw is None or weight_raw == "":
                weight_pounds = None
            else:
                try:
                    weight_pounds = int(weight_raw)
                except (TypeError, ValueError):
                    weight_pounds = None
            height_raw = person.get("height")
            height = str(height_raw).strip() if height_raw else None
            out.append(
                PlayerBioRow(
                    mlbam_id=int(person["id"]),
                    full_name=str(person.get("fullName") or ""),
                    first_name=person.get("firstName"),
                    last_name=person.get("lastName"),
                    use_name=person.get("useName"),
                    birth_date=person.get("birthDate"),
                    height=height,
                    weight_pounds=weight_pounds,
                    primary_position_abbr=primary_position_abbrev(
                        person.get("primaryPosition")
                    ),
                    bat_side=str(bat) if bat else None,
                    pitch_hand=str(pit) if pit else None,
                    primary_number=person.get("primaryNumber"),
                    name_slug=person.get("nameSlug"),
                    mlb_debut_date=person.get("mlbDebutDate"),
                    is_active=person.get("active"),
                    status_date=status_date,
                )
            )
    return out


def fetch_transactions(
    client: MlbStatsClient,
    *,
    start_date: date,
    end_date: date,
) -> list[TransactionRow]:
    data = client.get_json(
        "/transactions",
        {
            "startDate": start_date.isoformat(),
            "endDate": end_date.isoformat(),
            "sportId": 1,
        },
        use_disk_cache=False,
    )
    rows: list[TransactionRow] = []
    for tx in data.get("transactions") or []:
        person = tx.get("person") or {}
        from_team = tx.get("fromTeam") or {}
        to_team = tx.get("toTeam") or {}
        rows.append(
            TransactionRow(
                transaction_id=int(tx["id"]),
                mlbam_id=int(person["id"]) if person.get("id") is not None else None,
                transaction_date=str(tx.get("date") or tx.get("effectiveDate")),
                effective_date=tx.get("effectiveDate"),
                resolution_date=tx.get("resolutionDate"),
                type_code=str(tx.get("typeCode") or ""),
                type_desc=tx.get("typeDesc"),
                description=str(tx.get("description") or ""),
                from_team_id=int(from_team["id"]) if from_team.get("id") is not None else None,
                to_team_id=int(to_team["id"]) if to_team.get("id") is not None else None,
            )
        )
    return rows


def transaction_date_range(*, lookback_days: int) -> tuple[date, date]:
    end = date.today()
    start = end - timedelta(days=lookback_days)
    return start, end
