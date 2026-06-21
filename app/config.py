"""Application configuration.

Settings are read from environment variables (and a local .env file in
development) so that no credentials ever live in the codebase. In production
the platform injects the same variables directly into the process environment.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Required. Full PostgreSQL DSN, e.g.
    #   postgresql://user:pass@host/db?sslmode=require
    database_url: str

    # Connection pool sizing.
    db_pool_min_size: int = 1
    db_pool_max_size: int = 10

    # Abort individual queries that run longer than this (seconds) so a slow
    # query can never pin a pooled connection indefinitely.
    db_command_timeout: float = 30.0

    # asyncpg caches server-side prepared statements per connection. That is a
    # win on a direct connection, but it breaks against a transaction-mode
    # connection pooler (PgBouncer, Neon's "-pooler" endpoint) because a
    # connection is handed to a different client between statements. Setting
    # this to 0 disables the cache and makes the app safe behind a pooler.
    db_statement_cache_size: int = 0

    # Pagination guardrails.
    default_page_size: int = 20
    max_page_size: int = 100


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance.

    Caching means the environment is parsed once per process and the same
    object is reused everywhere, which also makes it trivial to override in
    tests via dependency injection.
    """
    return Settings()
