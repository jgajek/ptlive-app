"""Apply SQL migrations to Postgres."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from ptlive.config import app_root, load_dotenv

_MIGRATIONS_DDL = """
create table if not exists public.schema_migrations (
  filename    text primary key,
  applied_at  timestamptz not null default now()
);
"""


def migration_paths() -> list[Path]:
    mig_dir = app_root() / "db" / "migrations"
    return sorted(mig_dir.glob("*.sql"))


def database_url_from_env() -> str:
    from ptlive.config import AppConfig

    return AppConfig.from_env().database_url


def _ensure_migration_table(cur: Any) -> None:
    cur.execute(_MIGRATIONS_DDL)


def _applied_filenames(cur: Any) -> set[str]:
    cur.execute("select filename from public.schema_migrations")
    return {str(row[0]) for row in cur.fetchall()}


def apply_schema() -> None:
    try:
        import psycopg2
    except ImportError as exc:
        raise ImportError("Install psycopg2-binary") from exc

    paths = migration_paths()
    if not paths:
        raise FileNotFoundError(f"No migrations in {app_root() / 'db' / 'migrations'}")

    load_dotenv()
    db_url = database_url_from_env()
    print(f"Applying {len(paths)} migration(s) to Postgres…")
    with psycopg2.connect(db_url) as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            _ensure_migration_table(cur)
            applied = _applied_filenames(cur)
            for sql_path in paths:
                if sql_path.name in applied:
                    print(f"  skip: {sql_path.name}")
                    continue
                sql = sql_path.read_text(encoding="utf-8")
                print(f"  apply: {sql_path.name}")
                cur.execute(sql)
                cur.execute(
                    "insert into public.schema_migrations (filename) values (%s)",
                    (sql_path.name,),
                )
    print("Migrations up to date.")


def main() -> int:
    try:
        apply_schema()
        return 0
    except Exception as exc:
        print(f"Schema apply failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
