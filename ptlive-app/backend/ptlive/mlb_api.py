from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

import requests

BASE = "https://statsapi.mlb.com/api/v1"

# MLB Stats API primaryPosition.code when abbreviation is absent
_POSITION_NUM_TO_ABBR: dict[str, str] = {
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


def primary_position_abbrev(primary_position: dict[str, Any] | None) -> str | None:
    if not primary_position:
        return None
    abbr = str(primary_position.get("abbreviation") or "").strip()
    if abbr:
        return abbr
    code = primary_position.get("code")
    if code is None or code == "":
        return None
    return _POSITION_NUM_TO_ABBR.get(str(code), str(code))


class MlbStatsClient:
    def __init__(
        self,
        *,
        session: requests.Session | None = None,
        cache_dir: Path | None = None,
        delay_s: float = 0.25,
    ) -> None:
        self.session = session or requests.Session()
        self.cache_dir = cache_dir
        self.delay_s = delay_s
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _sleep(self) -> None:
        if self.delay_s > 0:
            time.sleep(self.delay_s)

    def _cache_path(self, key: str) -> Path:
        assert self.cache_dir is not None
        safe = key.replace("/", "_").replace("?", "_")
        if len(safe) > 180:
            digest = hashlib.sha256(key.encode()).hexdigest()
            safe = f"h{digest}"
        return self.cache_dir / f"{safe}.json"

    def get_json(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        use_disk_cache: bool = True,
    ) -> Any:
        key = path + "?" + "&".join(f"{k}={params[k]}" for k in sorted(params or {}))
        if use_disk_cache and self.cache_dir is not None:
            cp = self._cache_path(key)
            if cp.exists():
                return json.loads(cp.read_text())

        url = BASE + path
        self._sleep()
        r = self.session.get(url, params=params, timeout=60)
        r.raise_for_status()
        data = r.json()
        if use_disk_cache and self.cache_dir is not None:
            self._cache_path(key).write_text(json.dumps(data))
        return data

    def schedule_regular_season(self, season: int) -> list[dict[str, Any]]:
        games: list[dict[str, Any]] = []
        start = f"{season}-02-01"
        end = f"{season}-11-30"
        data = self.get_json(
            "/schedule",
            {
                "sportId": 1,
                "season": season,
                "gameType": "R",
                "startDate": start,
                "endDate": end,
            },
        )
        for day in data.get("dates") or []:
            games.extend(day.get("games") or [])
        return games

    def boxscore(self, game_pk: int, *, use_disk_cache: bool = True) -> dict[str, Any]:
        """Boxscores change until the game is official; use ``use_disk_cache=False`` for same-day PP checks."""
        return self.get_json(f"/game/{game_pk}/boxscore", use_disk_cache=use_disk_cache)

    def linescore(self, game_pk: int, *, use_disk_cache: bool = True) -> dict[str, Any]:
        """Live score and inning (separate from boxscore player stats)."""
        return self.get_json(f"/game/{game_pk}/linescore", use_disk_cache=use_disk_cache)

    def people_primary_meta(
        self,
        person_ids: list[int],
        *,
        chunk_size: int = 50,
    ) -> dict[int, dict[str, str | None]]:
        """Roster-style team abbreviation and primary position (e.g. SS, CF, P)."""
        out: dict[int, dict[str, str | None]] = {}
        unique = sorted(set(person_ids))
        for i in range(0, len(unique), chunk_size):
            chunk = unique[i : i + chunk_size]
            payload = self.get_json(
                "/people",
                {
                    "personIds": ",".join(str(x) for x in chunk),
                    "hydrate": "currentTeam,team",
                },
            )
            for person in payload.get("people") or []:
                pid = int(person["id"])
                pos_abbr = primary_position_abbrev(person.get("primaryPosition"))
                team = (person.get("currentTeam") or {}).get("abbreviation")
                out[pid] = {
                    "position": pos_abbr,
                    "team": str(team) if team else None,
                }
        return out

    def people_search(self, names: str) -> list[dict[str, Any]]:
        """Name search; ``names`` is typically last name or full name fragment."""
        data = self.get_json("/people/search", {"names": names})
        return list(data.get("people") or [])
