"""HTTP client for The Odds API (https://the-odds-api.com)."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

import requests

from ptlive.odds_api.markets import (
    ALL_PROP_MARKETS,
    ALL_PROP_MARKETS_WITH_ALTS,
    GAME_LINE_MARKETS,
)

BASE_URL = "https://api.the-odds-api.com/v4"
SPORT = "baseball_mlb"


class OddsClient:
    def __init__(
        self,
        *,
        api_key: str,
        session: requests.Session | None = None,
        delay_s: float = 0.3,
        cache_dir: Path | None = None,
    ) -> None:
        key = (api_key or "").strip()
        if not key:
            raise ValueError("Odds API key is required.")
        self.api_key = key
        self.session = session or requests.Session()
        self.delay_s = delay_s
        self.cache_dir = cache_dir
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.credits_remaining: int | None = None
        self.credits_used: int | None = None
        self.last_usage_cost: int | None = None

    @classmethod
    def from_env_or_key(cls, api_key: str | None = None, **kwargs: Any) -> OddsClient:
        key = (api_key or os.environ.get("ODDS_API_KEY") or "").strip()
        return cls(api_key=key, **kwargs)

    def _update_credits(self, resp: requests.Response) -> None:
        rem = resp.headers.get("x-requests-remaining")
        used = resp.headers.get("x-requests-used")
        cost = resp.headers.get("x-requests-last")
        if rem is not None:
            self.credits_remaining = int(rem)
        if used is not None:
            self.credits_used = int(used)
        if cost is not None:
            try:
                self.last_usage_cost = int(cost)
            except ValueError:
                self.last_usage_cost = None

    def _cache_path(self, key: str) -> Path | None:
        if self.cache_dir is None:
            return None
        safe = hashlib.sha256(key.encode()).hexdigest()
        return self.cache_dir / f"{safe}.json"

    def _get(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        use_cache: bool = False,
    ) -> Any:
        full_params = dict(params or {})
        full_params["apiKey"] = self.api_key

        cache_key = path + "?" + "&".join(
            f"{k}={v}" for k, v in sorted(full_params.items()) if k != "apiKey"
        )
        cp = self._cache_path(cache_key)
        if use_cache and cp and cp.exists():
            return json.loads(cp.read_text())

        url = BASE_URL + path
        time.sleep(self.delay_s)
        resp = self.session.get(url, params=full_params, timeout=60)
        self._update_credits(resp)
        resp.raise_for_status()
        data = resp.json()

        if cp:
            cp.write_text(json.dumps(data, indent=2))
        return data

    def events(self) -> list[dict[str, Any]]:
        """Upcoming/live MLB events (no credit cost)."""
        return self._get(f"/sports/{SPORT}/events", use_cache=False)

    def sport_odds(
        self,
        *,
        markets: tuple[str, ...] = GAME_LINE_MARKETS,
        regions: str = "us",
        odds_format: str = "american",
        use_cache: bool = False,
    ) -> list[dict[str, Any]]:
        """All upcoming MLB games with game lines (totals, h2h, etc.) in one call."""
        data = self._get(
            f"/sports/{SPORT}/odds",
            {
                "regions": regions,
                "markets": ",".join(markets),
                "oddsFormat": odds_format,
            },
            use_cache=use_cache,
        )
        return data if isinstance(data, list) else []

    def event_props(
        self,
        event_id: str,
        *,
        markets: tuple[str, ...] = ALL_PROP_MARKETS_WITH_ALTS,
        regions: str = "us",
        odds_format: str = "american",
        use_cache: bool = False,
    ) -> dict[str, Any]:
        return self._get(
            f"/sports/{SPORT}/events/{event_id}/odds",
            {
                "regions": regions,
                "markets": ",".join(markets),
                "oddsFormat": odds_format,
            },
            use_cache=use_cache,
        )

    def budget_info(self) -> dict[str, Any]:
        """Lightweight call to read credit headers (uses free /sports list)."""
        self._get("/sports")
        n_prop_markets = len(ALL_PROP_MARKETS_WITH_ALTS)
        n_game_markets = len(GAME_LINE_MARKETS)
        return {
            "credits_remaining": self.credits_remaining,
            "credits_used": self.credits_used,
            "markets_per_event": n_prop_markets,
            "cost_per_event": n_prop_markets,
            "game_line_markets": n_game_markets,
            "game_lines_cost": n_game_markets,
            "note": (
                f"Player props: ~{n_prop_markets} credits per event "
                f"(1 region × {n_prop_markets} markets with alt lines). "
                f"Game lines (totals+h2h+spreads): {n_game_markets} credits for the full slate."
            ),
        }
