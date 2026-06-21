"""Reusable FastAPI dependencies."""

import asyncpg
from fastapi import Request


def get_pool(request: Request) -> asyncpg.Pool:
    """Return the connection pool stored on the application state.

    The pool is created once during the lifespan startup hook (see
    ``app.main``) and attached to ``app.state``. Exposing it as a dependency
    keeps request handlers decoupled from how the pool is constructed and makes
    it straightforward to substitute a test pool.
    """
    return request.app.state.pool
