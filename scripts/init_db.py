"""Apply the database schema.

Run once against a fresh database (local or Neon) before seeding:

    python -m scripts.init_db

The DDL in sql/schema.sql is idempotent (CREATE ... IF NOT EXISTS), so this is
safe to re-run. Schema management is deliberately a separate, explicit step
rather than something the web app does on startup: the application's job is to
serve traffic, not mutate the database structure.
"""

import asyncio
import sys
from pathlib import Path

# Allow running as either "python -m scripts.init_db" or
# "python scripts/init_db.py" by ensuring the project root is importable.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import asyncpg  # noqa: E402

from app.config import get_settings  # noqa: E402

SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"


async def main() -> None:
    settings = get_settings()
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")

    conn = await asyncpg.connect(
        dsn=settings.database_url,
        statement_cache_size=settings.db_statement_cache_size,
    )
    try:
        await conn.execute(schema_sql)
        print("Schema applied successfully.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
