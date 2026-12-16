"""Cursor pagination for descending (timestamp, id) lists."""

import base64
import json
from collections.abc import Callable, Sequence
from datetime import datetime
from uuid import UUID

from .errors import ApiError

DEFAULT_LIMIT = 50
MAX_LIMIT = 100


def encode_cursor(timestamp: datetime, row_id: UUID) -> str:
    payload = json.dumps(
        {"t": timestamp.isoformat(), "i": str(row_id)}, separators=(",", ":")
    ).encode()
    return base64.urlsafe_b64encode(payload).decode().rstrip("=")


def decode_cursor(value: str) -> tuple[datetime, UUID]:
    """Decode an opaque cursor; a malformed one is a client error, not a crash."""
    try:
        padded = value + "=" * (-len(value) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
        return datetime.fromisoformat(data["t"]), UUID(data["i"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise ApiError(400, "INVALID_CURSOR", "Invalid pagination cursor.") from None


def build_page[T](
    items: Sequence[T], limit: int, key: Callable[[T], tuple[datetime, UUID]]
) -> tuple[list[T], str | None]:
    """Split an over-fetched list into a page and the next cursor."""
    has_more = len(items) > limit
    page = list(items[:limit])
    cursor = encode_cursor(*key(page[-1])) if has_more and page else None
    return page, cursor
