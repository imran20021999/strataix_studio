"""Shared service helpers."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy.orm import Session

from ..errors import ApiError


@contextmanager
def transaction(db: Session) -> Iterator[None]:
    """One commit per use case; any exception rolls the whole unit back."""
    try:
        yield
        db.commit()
    except Exception:
        db.rollback()
        raise


def parse_uuid(value: str) -> UUID:
    """Return a UUID or a 404 — ids are opaque to clients."""
    try:
        return UUID(value)
    except (ValueError, AttributeError):
        raise ApiError(404, "NOT_FOUND", "Not found.") from None
