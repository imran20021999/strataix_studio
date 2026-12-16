"""Encryption of stored secrets with AES-256-GCM.

A sealed value is `version | nonce | ciphertext`. The tenant and row ids are authenticated with
it, so a ciphertext copied to another row or workspace does not decrypt. The master key comes
from `MASTER_ENCRYPTION_KEY` and never enters the database.
"""

import base64
import binascii
import os
from functools import lru_cache
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import get_settings

KEY_BYTES = 32
NONCE_BYTES = 12
VERSION = b"\x01"
# Stands in for a stored header value in responses; sending it back keeps the stored value.
SECRET_MASK = "********"


class SecretError(Exception):
    """The master key is unusable, or a stored secret cannot be opened with it."""


class SecretBox:
    def __init__(self, key: bytes) -> None:
        if len(key) != KEY_BYTES:
            raise SecretError(f"The master key must be {KEY_BYTES} bytes.")
        self._cipher = AESGCM(key)

    def seal(self, plaintext: str, *, tenant_id: UUID, row_id: UUID) -> bytes:
        nonce = os.urandom(NONCE_BYTES)
        context = _context(tenant_id, row_id)
        return VERSION + nonce + self._cipher.encrypt(nonce, plaintext.encode(), context)

    def open(self, sealed: bytes, *, tenant_id: UUID, row_id: UUID) -> str:
        if sealed[:1] != VERSION:
            raise SecretError("Unknown secret format.")
        nonce, ciphertext = sealed[1 : 1 + NONCE_BYTES], sealed[1 + NONCE_BYTES :]
        try:
            plaintext = self._cipher.decrypt(nonce, ciphertext, _context(tenant_id, row_id))
        except (InvalidTag, ValueError):
            raise SecretError("The stored secret cannot be decrypted.") from None
        return plaintext.decode()


def _context(tenant_id: UUID, row_id: UUID) -> bytes:
    return f"{tenant_id}|{row_id}".encode()


def load_box(encoded: str | None) -> SecretBox:
    """A box for a base64 master key, or `SecretError` naming what is wrong."""
    if not encoded:
        raise SecretError("MASTER_ENCRYPTION_KEY is not set. Run scripts/init-secrets.sh.")
    try:
        key = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise SecretError("MASTER_ENCRYPTION_KEY must be base64.") from None
    return SecretBox(key)


@lru_cache
def master_box() -> SecretBox:
    return load_box(get_settings().master_encryption_key)
