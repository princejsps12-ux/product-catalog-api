"""Seed the products table with a large, realistic-ish dataset.

    python -m scripts.seed                  # 200,000 rows, table truncated first
    python -m scripts.seed --count 50000    # fewer rows
    python -m scripts.seed --no-truncate    # append instead of replacing

Design notes:

* Rows are inserted with PostgreSQL's COPY protocol via asyncpg's
  ``copy_records_to_table``, in batches. COPY is dramatically faster than
  row-by-row INSERTs because it streams rows in a single binary-framed command
  instead of paying per-row round trips and statement parsing.

* created_at values are intentionally quantized to whole minutes over a 90-day
  window. With 200k rows spread across ~130k minutes, many rows end up sharing
  the same created_at. That is exactly the condition that makes the id
  tiebreaker in the cursor necessary, so the seed exercises the real edge case
  rather than hiding it.

* updated_at is sometimes pushed later than created_at to simulate edits. This
  mirrors production data where the two columns diverge, and is why the API
  paginates on the immutable created_at, never on updated_at.
"""

import argparse
import asyncio
import random
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import asyncpg  # noqa: E402

from app.config import get_settings  # noqa: E402

DEFAULT_COUNT = 200_000
DEFAULT_BATCH_SIZE = 10_000
WINDOW_DAYS = 90

CATEGORIES = [
    "Electronics",
    "Books",
    "Home & Kitchen",
    "Sports & Outdoors",
    "Toys & Games",
    "Clothing",
    "Beauty",
    "Automotive",
    "Garden",
    "Office",
]

ADJECTIVES = [
    "Compact", "Premium", "Wireless", "Ergonomic", "Portable", "Rechargeable",
    "Stainless", "Eco-Friendly", "Heavy-Duty", "Lightweight", "Adjustable",
    "Foldable", "Smart", "Classic", "Deluxe", "Vintage", "Modern", "Rugged",
]

MATERIALS = [
    "Aluminum", "Bamboo", "Cotton", "Leather", "Silicone", "Ceramic",
    "Carbon Fiber", "Oak", "Glass", "Titanium", "Wool", "Recycled Plastic",
]

NOUNS = [
    "Headphones", "Water Bottle", "Backpack", "Desk Lamp", "Notebook",
    "Coffee Mug", "Phone Stand", "Keyboard", "Yoga Mat", "Sneakers",
    "Travel Pillow", "Wallet", "Toolset", "Planter", "Blender", "Charger",
    "Sunglasses", "Jacket", "Frying Pan", "Board Game",
]


def build_record(now_floor: datetime) -> tuple[str, str, Decimal, datetime, datetime]:
    """Generate a single product row (excluding the identity id column)."""
    name = f"{random.choice(ADJECTIVES)} {random.choice(MATERIALS)} {random.choice(NOUNS)}"
    category = random.choice(CATEGORIES)

    # Prices as exact 2-decimal values: build from an integer number of cents so
    # we never introduce binary floating-point rounding into money.
    price = Decimal(random.randint(100, 200_000)) / Decimal(100)

    minutes_ago = random.randint(0, WINDOW_DAYS * 24 * 60)
    created_at = now_floor - timedelta(minutes=minutes_ago)

    if random.random() < 0.3 and minutes_ago > 0:
        updated_at = created_at + timedelta(minutes=random.randint(1, minutes_ago))
    else:
        updated_at = created_at

    return name, category, price, created_at, updated_at


async def seed(count: int, batch_size: int, truncate: bool) -> None:
    settings = get_settings()
    now_floor = datetime.now(timezone.utc).replace(second=0, microsecond=0)

    conn = await asyncpg.connect(
        dsn=settings.database_url,
        statement_cache_size=settings.db_statement_cache_size,
    )
    try:
        if truncate:
            await conn.execute("TRUNCATE TABLE products RESTART IDENTITY")
            print("Truncated products table.")

        columns = ["name", "category", "price", "created_at", "updated_at"]
        inserted = 0

        while inserted < count:
            this_batch = min(batch_size, count - inserted)
            records = [build_record(now_floor) for _ in range(this_batch)]
            await conn.copy_records_to_table(
                "products", records=records, columns=columns
            )
            inserted += this_batch
            print(f"  inserted {inserted:,} / {count:,}", end="\r", flush=True)

        print(f"\nSeed complete: {inserted:,} products.")
    finally:
        await conn.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed the products table.")
    parser.add_argument("--count", type=int, default=DEFAULT_COUNT)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument(
        "--truncate",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Truncate the table before seeding (default: enabled).",
    )
    parser.add_argument(
        "--random-seed",
        type=int,
        default=None,
        help="Seed the RNG for reproducible data.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.random_seed is not None:
        random.seed(args.random_seed)
    asyncio.run(seed(args.count, args.batch_size, args.truncate))


if __name__ == "__main__":
    main()
