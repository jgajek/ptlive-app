"""Application configuration (Docker / local Postgres)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def app_root() -> Path:
    """ptlive-app/ root (migrations, .env). Override with PTLIVE_APP_ROOT in Docker."""
    override = os.environ.get("PTLIVE_APP_ROOT", "").strip()
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[2]


def load_dotenv() -> None:
    try:
        from dotenv import load_dotenv as _load
    except ImportError:
        return
    root = app_root()
    for path in (root / ".env", Path.cwd() / ".env"):
        if path.is_file():
            _load(path, override=False)


@dataclass(frozen=True)
class AppConfig:
    database_url: str
    mlb_season: int
    transaction_lookback_days: int
    mlb_cache_dir: Path | None

    @classmethod
    def from_env(cls) -> AppConfig:
        load_dotenv()
        url = (
            os.environ.get("DATABASE_URL", "").strip()
            or os.environ.get("DIRECT_URL", "").strip()
        )
        if not url:
            raise ValueError(
                "Set DATABASE_URL (e.g. postgresql://ptlive:ptlive@db:5432/ptlive)"
            )
        season = int(os.environ.get("MLB_SEASON", "2026"))
        lookback = int(os.environ.get("TRANSACTION_LOOKBACK_DAYS", "7"))
        cache = os.environ.get("MLB_CACHE_DIR", "").strip()
        cache_dir = Path(cache) if cache else None
        return cls(
            database_url=url,
            mlb_season=season,
            transaction_lookback_days=lookback,
            mlb_cache_dir=cache_dir,
        )
