-- Products catalog schema.
--
-- The two indexes below are the whole reason keyset pagination is fast here.
-- Each one exactly matches a sort order the API issues, so the database can
-- answer a page request with a single index descent + short forward scan
-- instead of scanning and discarding rows.

CREATE TABLE IF NOT EXISTS products (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        TEXT           NOT NULL,
    category    TEXT           NOT NULL,
    price       NUMERIC(10, 2) NOT NULL,
    created_at  TIMESTAMPTZ    NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ    NOT NULL DEFAULT now()
);

-- Unfiltered "newest first" pagination:
--   ORDER BY created_at DESC, id DESC
--   WHERE (created_at, id) < (cursor_created_at, cursor_id)
-- The column order and DESC/DESC direction mirror the query's ORDER BY so the
-- row-value comparison maps straight onto the index.
CREATE INDEX IF NOT EXISTS idx_products_created_at_id
    ON products (created_at DESC, id DESC);

-- Category-filtered pagination:
--   WHERE category = $1 AND (created_at, id) < ($2, $3)
--   ORDER BY created_at DESC, id DESC
-- Leading equality column (category) + the same (created_at DESC, id DESC)
-- range keys keeps the filtered query index-driven instead of falling back to
-- a filtered scan over the table.
CREATE INDEX IF NOT EXISTS idx_products_category_created_at_id
    ON products (category, created_at DESC, id DESC);
