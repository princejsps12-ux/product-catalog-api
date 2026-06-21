"""HTTP routes for browsing the product catalog."""

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config import Settings, get_settings
from app.dependencies import get_pool
from app.models import Product, ProductPage
from app.pagination import decode_cursor, encode_cursor
from app.repositories.products import fetch_categories, fetch_products

router = APIRouter(tags=["products"])


def _resolve_limit(limit: int | None, settings: Settings) -> int:
    """Apply the default page size and enforce the hard maximum."""
    if limit is None:
        return settings.default_page_size
    if limit < 1 or limit > settings.max_page_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"limit must be between 1 and {settings.max_page_size}",
        )
    return limit


def _normalize_category(category: str | None) -> str | None:
    """Trim the category and reject a blank value.

    An unknown-but-well-formed category is intentionally *not* an error: it
    yields an empty page. Categories are data, not part of the API contract, so
    validating against a hardcoded list would force a deploy every time
    merchandising adds one.
    """
    if category is None:
        return None
    cleaned = category.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="category must not be blank",
        )
    return cleaned


@router.get(
    "/products",
    response_model=ProductPage,
    summary="List products, newest first, with cursor pagination",
)
async def list_products(
    category: str | None = Query(
        default=None,
        max_length=100,
        description="Filter to a single category. Unknown categories return an empty page.",
    ),
    cursor: str | None = Query(
        default=None,
        description="Opaque token from a previous response's next_cursor. Omit for the first page.",
    ),
    limit: int | None = Query(
        default=None,
        description="Page size. Defaults and is capped server-side.",
    ),
    pool: asyncpg.Pool = Depends(get_pool),
    settings: Settings = Depends(get_settings),
) -> ProductPage:
    page_size = _resolve_limit(limit, settings)
    normalized_category = _normalize_category(category)
    parsed_cursor = decode_cursor(cursor) if cursor is not None else None

    # Fetch one row beyond the page. If it comes back, there is another page;
    # we use the extra row's existence to set next_cursor and then drop it. This
    # avoids a separate COUNT(*) on every request.
    rows = await fetch_products(
        pool,
        limit=page_size + 1,
        category=normalized_category,
        cursor=parsed_cursor,
    )

    has_more = len(rows) > page_size
    page_rows = rows[:page_size]

    next_cursor = None
    if has_more:
        last = page_rows[-1]
        next_cursor = encode_cursor(last["created_at"], last["id"])

    items = [Product.model_validate(dict(row)) for row in page_rows]
    return ProductPage(items=items, next_cursor=next_cursor)


@router.get(
    "/categories",
    response_model=list[str],
    summary="Distinct categories, for populating a filter dropdown",
)
async def list_categories(
    pool: asyncpg.Pool = Depends(get_pool),
) -> list[str]:
    return await fetch_categories(pool)
