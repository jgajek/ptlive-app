"""Run API: python -m ptlive.api"""

from __future__ import annotations

import os

import uvicorn

from ptlive.config import load_dotenv


def main() -> None:
    load_dotenv()
    host = os.environ.get("PTLIVE_API_HOST", "127.0.0.1")
    port = int(os.environ.get("PTLIVE_API_PORT", "8000"))
    reload = os.environ.get("PTLIVE_API_RELOAD", "").lower() in ("1", "true", "yes")
    uvicorn.run("ptlive.api.app:app", host=host, port=port, reload=reload)


if __name__ == "__main__":
    main()
