"""Cursor encoding/decoding for keyset pagination.

A cursor is the (created_at, id) of the last row a client has seen. The next
request walks strictly past that point. We expose it to clients as an opaque,
URL-safe base64 token rather than two raw query params so that:

  * clients treat it as a black box and don't construct boundaries by hand
    (which would couple them to our sort key), and
  * the encoding is in one place and validated in one place.

The encoded payload is simply "<created_at ISO 8601>,<id>". created_at's ISO
form contains no comma, so the value splits unambiguously on the last comma.
"""

import base64
import binascii
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Cursor:
    created_at: datetime
    id: int


class InvalidCursorError(ValueError):
    """Raised when a cursor token cannot be decoded into a valid Cursor."""


def encode_cursor(created_at: datetime, id: int) -> str:
    payload = f"{created_at.isoformat()},{id}"
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")


def decode_cursor(token: str) -> Cursor:
    """Decode a client-supplied cursor token.

    Every failure mode (bad base64, bad UTF-8, missing separator, unparseable
    timestamp or id) is funneled into InvalidCursorError so the API layer can
    return a single clean 400. Client input is never trusted: the parsed values
    are passed to the database exclusively as bound query parameters.
    """
    try:
        decoded = base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8")
        created_at_str, id_str = decoded.rsplit(",", 1)
        created_at = datetime.fromisoformat(created_at_str)
        product_id = int(id_str)
    except (binascii.Error, ValueError, UnicodeDecodeError) as exc:
        raise InvalidCursorError("Malformed cursor") from exc

    if created_at.tzinfo is None:
        # Comparing a naive timestamp against a timestamptz column is a bug
        # waiting to happen; reject it explicitly.
        raise InvalidCursorError("Cursor timestamp must be timezone-aware")

    return Cursor(created_at=created_at, id=product_id)
