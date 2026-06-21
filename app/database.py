"""Database connection management.

A single asyncpg connection pool is created at application startup and reused
for the lifetime of the process. asyncpg is the lowest-overhead PostgreSQL
driver for Python; because this service is built around a few hand-tuned,
index-driven queries (keyset pagination), we want the SQL to be explicit and
the driver to stay out of the way rather than mediated by an ORM.
"""

import asyncpg

from app.config import Settings


async def create_pool(settings: Settings) -> asyncpg.Pool:
    """Create and return a connection pool from application settings."""
    return await asyncpg.create_pool(
        dsn=settings.database_url,
        min_size=settings.db_pool_min_size,
        max_size=settings.db_pool_max_size,
        command_timeout=settings.db_command_timeout,
        statement_cache_size=settings.db_statement_cache_size,
    )
