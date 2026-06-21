# Product Catalog API

A backend for browsing a large product catalog (~200k rows) newest-first, with
category filtering and **cursor (keyset) pagination** that stays fast on deep
pages and correct while the dataset changes underneath the reader.

Built with FastAPI, asyncpg, and PostgreSQL (Neon-friendly).

## Live demo

- API: <https://product-catalog-api-irlc.onrender.com>
- Browsable UI: <https://product-catalog-api-irlc.onrender.com/ui/>
- Interactive docs: <https://product-catalog-api-irlc.onrender.com/docs>

> Hosted on Render's free tier, which sleeps after inactivity — the first
> request can take ~50s to wake the instance (and the Neon database) up.

## Why keyset pagination

The whole design is driven by two requirements: deep pages must stay fast, and
a reader must never see a product twice or miss one while products are being
added or edited.

Offset pagination (`OFFSET n LIMIT m`) fails both:

- **Slow on deep pages.** `OFFSET 100000` makes PostgreSQL read and discard
  100,000 rows before returning the page. Cost grows with depth.
- **Incorrect under writes.** OFFSET addresses rows by position. An insert ahead
  of the reader shifts every later row down by one, so the reader sees a row
  twice; a delete shifts the other way and a row is skipped.

Keyset pagination addresses rows by **value** instead of position:

- The cursor is the `(created_at, id)` of the last row returned.
- The next page is `WHERE (created_at, id) < (cursor_created_at, cursor_id)
  ORDER BY created_at DESC, id DESC LIMIT :page_size`, served by a composite
  index as a single descent + short scan — cost independent of depth.
- We sort on **`created_at` (immutable), not `updated_at`.** Editing a product
  must not move it within the result set mid-browse. created_at never changes,
  so new rows only ever appear *above* the cursor and already-seen rows never
  reorder — that is what guarantees no duplicates and no misses.
- **`id` is the tiebreaker** because many products share a `created_at`. Without
  a unique second sort key the page boundary is ambiguous and rows at the edge
  can be skipped or repeated.

The cursor is exposed as an opaque URL-safe base64 token (`base64("created_at,id")`)
so clients treat it as a black box and never construct boundaries by hand.

## Tech choices

- **FastAPI** — typed query-param parsing and response validation for free, plus
  auto-generated OpenAPI docs at `/docs`.
- **asyncpg over an ORM** — this service is one table and a few hand-tuned,
  index-driven queries. Raw asyncpg keeps the SQL explicit (so the row-value
  comparison provably maps to the index) and is the fastest Postgres driver for
  Python. An ORM would add abstraction without payback here; for a multi-table
  transactional app, SQLAlchemy async + Alembic would be the better trade.
- **pydantic-settings** — configuration strictly from environment variables.

## Project layout

```
app/
  main.py              # app factory, lifespan-managed pool, route wiring
  config.py            # env-driven settings
  database.py          # asyncpg pool factory
  dependencies.py      # get_pool() FastAPI dependency
  models.py            # Pydantic request/response schemas
  pagination.py        # cursor encode/decode + validation
  errors.py            # centralized exception handlers
  routers/products.py  # GET /products, GET /categories
  repositories/products.py  # SQL data-access layer
sql/schema.sql         # table + indexes (idempotent)
scripts/init_db.py     # apply schema
scripts/seed.py        # generate 200k products via COPY
static/index.html      # optional minimal browser UI
```

## Configuration

All config comes from environment variables (a local `.env` is read in
development). Copy the template and fill in your database URL:

```bash
cp .env.example .env
```

| Variable                 | Required | Default | Notes |
|--------------------------|----------|---------|-------|
| `DATABASE_URL`           | yes      | —       | Full Postgres DSN. Neon: keep `?sslmode=require`. |
| `DB_POOL_MIN_SIZE`       | no       | 1       | Pool minimum connections. |
| `DB_POOL_MAX_SIZE`       | no       | 10      | Pool maximum connections. |
| `DB_STATEMENT_CACHE_SIZE`| no       | 0       | Keep `0` behind a transaction pooler (Neon `-pooler`, PgBouncer). |
| `DEFAULT_PAGE_SIZE`      | no       | 20      | Page size when `limit` is omitted. |
| `MAX_PAGE_SIZE`          | no       | 100     | Hard cap; larger `limit` is rejected with 400. |

> **Neon note:** for a web service, use Neon's **pooled** connection string (the
> host contains `-pooler`). Because that endpoint runs PgBouncer in transaction
> mode, asyncpg's prepared-statement cache must be off (`DB_STATEMENT_CACHE_SIZE=0`,
> the default here). Use the direct connection string for `init_db`/`seed` if you
> prefer.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # then edit DATABASE_URL

python -m scripts.init_db        # create table + indexes (run once)
python -m scripts.seed           # generate 200,000 products

uvicorn app.main:app --reload
```

- API: `http://localhost:8000/products`
- Interactive docs: `http://localhost:8000/docs`
- Minimal UI: `http://localhost:8000/ui/`

### Seed options

```bash
python -m scripts.seed --count 50000      # fewer rows
python -m scripts.seed --no-truncate      # append instead of replacing
python -m scripts.seed --random-seed 42   # reproducible data
```

The seed uses PostgreSQL's COPY protocol (`copy_records_to_table`) in batches —
far faster than row-by-row INSERTs. created_at values are quantized to whole
minutes so many rows deliberately share a timestamp, exercising the id
tiebreaker.

## API

### `GET /products`

Returns a page of products, newest first.

| Query param | Type   | Description |
|-------------|--------|-------------|
| `category`  | string | Optional. Filter to one category. Unknown-but-valid category returns an empty page. |
| `cursor`    | string | Optional. The `next_cursor` from a previous response. Omit for the first page. |
| `limit`     | int    | Optional. Page size; defaults to `DEFAULT_PAGE_SIZE`, capped at `MAX_PAGE_SIZE`. |

Response:

```json
{
  "items": [
    {
      "id": 199998,
      "name": "Ergonomic Bamboo Desk Lamp",
      "category": "Home & Kitchen",
      "price": "42.50",
      "created_at": "2026-06-22T10:31:00+00:00",
      "updated_at": "2026-06-22T10:31:00+00:00"
    }
  ],
  "next_cursor": "MjAyNi0wNi0yMlQxMDozMTowMCswMDowMCwxOTk5OTg="
}
```

`next_cursor` is `null` on the last page. To page through: call `/products`,
then repeatedly call `/products?cursor=<next_cursor>` until `next_cursor` is
`null`.

### `GET /categories`

Returns the distinct list of categories (drives the UI dropdown).

### Errors

Consistent JSON body `{"detail": "..."}`:

| Status | When |
|--------|------|
| 400    | Invalid cursor, blank category, or `limit` out of range. |
| 422    | Wrong query-param type (e.g. non-integer `limit`). |
| 503    | Database error. |
| 504    | Query exceeded `DB_COMMAND_TIMEOUT`. |

Client input is never interpolated into SQL — category, cursor parts, and limit
are always passed as bound query parameters.

## Verify the index is used

After seeding, confirm a deep page is index-driven (no sequential scan):

```sql
EXPLAIN ANALYZE
SELECT id, created_at FROM products
WHERE (created_at, id) < ('2026-04-01T00:00:00+00:00', 50000)
ORDER BY created_at DESC, id DESC
LIMIT 20;
```

You should see an `Index Scan` (or `Index Only Scan`) on
`idx_products_created_at_id`, not a `Seq Scan`.

## Deploy (Render + Neon)

The app reads `DATABASE_URL` from the environment and binds to the `PORT` that
Render provides. `render.yaml` is included as a blueprint.

Start command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Steps:

1. Create a Neon database; copy its **pooled** connection string.
2. From a machine with the repo, run `python -m scripts.init_db` and
   `python -m scripts.seed` against that database (one-time).
3. Create a Render Web Service from the repo (or via `render.yaml`), set
   `DATABASE_URL` in the dashboard, and deploy. `DB_STATEMENT_CACHE_SIZE` is set
   to `0` for the pooled endpoint.
4. Health check path: `/health` (runs a real `SELECT 1`).
