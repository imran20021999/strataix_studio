"""Stored header values: sealing them, and merging an edit with what is already stored."""

import json
from collections.abc import Mapping
from uuid import UUID

from ..crypto import SECRET_MASK, SecretError, master_box
from ..errors import ApiError


def seal(headers: Mapping[str, str], *, tenant_id: UUID, row_id: UUID) -> bytes:
    return master_box().seal(json.dumps(dict(headers)), tenant_id=tenant_id, row_id=row_id)


def open_headers(sealed: bytes | None, *, tenant_id: UUID, row_id: UUID) -> dict[str, str]:
    if sealed is None:
        return {}
    return dict(json.loads(open_secret(sealed, tenant_id=tenant_id, row_id=row_id)))


def open_secret(sealed: bytes, *, tenant_id: UUID, row_id: UUID) -> str:
    try:
        return master_box().open(sealed, tenant_id=tenant_id, row_id=row_id)
    except SecretError:
        raise ApiError(
            503, "SECRET_UNREADABLE", "A saved secret cannot be read. Enter it again."
        ) from None


def needs_stored(incoming: Mapping[str, str] | None) -> bool:
    """Whether an edit depends on what is saved. A full replacement must not have to open it,
    so a secret that can no longer be decrypted can still be typed again."""
    return incoming is None or SECRET_MASK in incoming.values()


def merge(
    stored: Mapping[str, str], incoming: Mapping[str, str], *, may_keep: bool
) -> dict[str, str]:
    """The headers to store. A masked value means "keep what is saved" for that header."""
    saved = {name.lower(): value for name, value in stored.items()}
    merged: dict[str, str] = {}
    for name, value in incoming.items():
        if value != SECRET_MASK:
            merged[name] = value
            continue
        if not may_keep or name.lower() not in saved:
            raise reenter(f"Enter the value of {name} again.")
        merged[name] = saved[name.lower()]
    return merged


def reenter(message: str) -> ApiError:
    return ApiError(400, "VALIDATION_ERROR", "Check the highlighted fields.", {"headers": message})
