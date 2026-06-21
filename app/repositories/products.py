"""Data access for the products table.

Pagination strategy: keyset (a.k.a. cursor) pagination, not OFFSET/LIMIT.

Why not OFFSET:
  * Slow on deep pages. ``OFFSET 100000 LIMIT 20`` makes PostgreSQL read and
    throw away 100,000 rows before returning 20. The cost grows linearly with
    page depth, so the deepest pages are the slowest.
  * Incorrect under concurrent writes. OFFSET addresses rows by position. If a
    row is inserted ahead of the reader between two page requests, every later
    row shifts down by one: the reader sees a row twice. A delete shifts the
    other way and the reader skips a row.

Why keyset fixes both:
  * It addresses rows by *value* — the (created_at, id) of the last row seen —
    and seeks directly to that point through a composite index. Work per page is
    proportional to the page size, independent of how deep you are.
  * Sorting on created_at, which is immutable, means the order of already-seen
    rows never changes. New rows only appear *above* the cursor (newer
    created_at); they never slot in between rows already returned. A reader
    walking downward therefore never duplicates and never misses a row.

Sort key: (created_at DESC, id DESC).
  * created_at, not updated_at: an update must not move a row to a new position
    mid-browse. created_at is write-once; sorting on the mutable updated_at
    would reorder rows and reintroduce the duplicate/skip problem.
  * id as the tiebreaker: many rows share a created_at (see scripts/seed.py).
    Without a unique second key the page boundary is ambiguous and edge rows can
    be skipped or repeated. id is unique, so (created_at, id) is a total order
    and the boundary is exact.

The WHERE clause is a row-value comparison:
    WHERE (created_at, id) < ($1, $2)
PostgreSQL satisfies this directly from the matching composite index, turning a
page fetch into one index descent plus a short forward read.

SQL safety: column names and the placeholder positions are the only things
interpolated into the query string, and both are values this module controls.
Every client-derived value (category, cursor parts, limit) is bound as a query
parameter, never concatenated into SQL.
"""

import asyncpg

from app.pagination import Cursor

_COLUMNS = "id, name, category, price, created_at, updated_at"


async def fetch_products(
    pool: asyncpg.Pool,
    *,
    limit: int,
    category: str | None = None,
    cursor: Cursor | None = None,
) -> list[asyncpg.Record]:
    conditions: list[str] = []
    params: list[object] = []

    if category is not None:
        params.append(category)
        conditions.append(f"category = ${len(params)}")

    if cursor is not None:
        params.append(cursor.created_at)
        params.append(cursor.id)
        conditions.append(f"(created_at, id) < (${len(params) - 1}, ${len(params)})")

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    params.append(limit)
    query = (
        f"SELECT {_COLUMNS} "
        f"FROM products "
        f"{where_clause} "
        f"ORDER BY created_at DESC, id DESC "
        f"LIMIT ${len(params)}"
    )

    return await pool.fetch(query, *params)


async def fetch_categories(pool: asyncpg.Pool) -> list[str]:
    """Return the distinct set of categories, for populating UI filters."""
    rows = await pool.fetch(
        "SELECT DISTINCT category FROM products ORDER BY category"
    )
    return [row["category"] for row in rows]
