"""Application entry point.

Wires together configuration, the database pool, routes, error handling, and the
optional static UI. The pool is opened on startup and closed on shutdown via the
lifespan context manager so a single pool is shared across all requests and torn
down cleanly.
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import asyncpg
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import create_pool
from app.errors import register_exception_handlers
from app.routers import products

logging.basicConfig(level=logging.INFO)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.pool = await create_pool(settings)
    try:
        yield
    finally:
        await app.state.pool.close()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Product Catalog API",
        version="0.1.0",
        lifespan=lifespan,
    )

    register_exception_handlers(app)
    app.include_router(products.router)

    @app.get("/health", tags=["meta"])
    async def health() -> dict[str, str]:
        """Liveness + database readiness check.

        Runs a trivial query so the platform's health probe fails fast if the
        database is unreachable, not merely if the process is up.
        """
        pool: asyncpg.Pool = app.state.pool
        await pool.fetchval("SELECT 1")
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    async def root() -> RedirectResponse:
        return RedirectResponse(url="/ui/")

    # Optional minimal browser UI. Mounted last so it never shadows API routes.
    app.mount("/ui", StaticFiles(directory=STATIC_DIR, html=True), name="ui")

    return app


app = create_app()
