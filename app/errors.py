"""Centralized exception handling.

Translates internal exceptions into clean, consistent JSON error responses with
appropriate HTTP status codes. All bodies share the shape ``{"detail": "..."}``,
matching FastAPI's own HTTPException output, so clients see one error format
across the whole API. Database internals are logged but never leaked to clients.
"""

import asyncio
import logging

import asyncpg
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.pagination import InvalidCursorError

logger = logging.getLogger("product_catalog")


def _error(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": message})


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(InvalidCursorError)
    async def _handle_invalid_cursor(request: Request, exc: InvalidCursorError):
        return _error(status.HTTP_400_BAD_REQUEST, "Invalid cursor")

    @app.exception_handler(asyncio.TimeoutError)
    async def _handle_timeout(request: Request, exc: asyncio.TimeoutError):
        logger.warning("Query timed out: %s %s", request.method, request.url.path)
        return _error(status.HTTP_504_GATEWAY_TIMEOUT, "The request timed out")

    @app.exception_handler(asyncpg.PostgresError)
    async def _handle_db_error(request: Request, exc: asyncpg.PostgresError):
        logger.exception(
            "Database error on %s %s", request.method, request.url.path
        )
        return _error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The service is temporarily unavailable",
        )
