"""API request/response schemas."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_serializer


class Product(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    price: Decimal
    created_at: datetime
    updated_at: datetime

    @field_serializer("price")
    def serialize_price(self, value: Decimal) -> str:
        # Money is returned as a fixed 2-decimal string. Serializing Decimal
        # through a float would reintroduce binary rounding error; a string
        # preserves the exact stored value and is unambiguous for clients.
        return f"{value:.2f}"


class ProductPage(BaseModel):
    items: list[Product]
    # Opaque token to fetch the next page. null means this is the last page.
    next_cursor: str | None
