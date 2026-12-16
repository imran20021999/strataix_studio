"""Password hashing, session token minting, and cookie helpers.

Database persistence lives in repositories/sessions.py; rules live in services/auth.py.
"""

import base64
import hashlib
import hmac
import secrets
from datetime import timedelta
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

COOKIE_NAME = "sx_session"
SESSION_TTL = timedelta(days=30)

# Accounts created before Argon2 hold `scrypt$N$r$p$salt$hash`; they are rehashed on login.
SCRYPT_MAX_MEM = 64 * 1024 * 1024
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash with Argon2id."""
    return _hasher.hash(password)


def needs_rehash(stored: str) -> bool:
    """True for legacy scrypt hashes and for outdated Argon2 parameters."""
    if not stored.startswith("$argon2"):
        return True
    return _hasher.check_needs_rehash(stored)


def verify_password(password: str, stored: str) -> bool:
    """Constant-time verification; returns False for malformed hashes."""
    if stored.startswith("$argon2"):
        try:
            return _hasher.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False
    return _verify_scrypt(password, stored)


def _verify_scrypt(password: str, stored: str) -> bool:
    parts = stored.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt = base64.b64decode(parts[4])
        expected = base64.b64decode(parts[5])
    except (ValueError, TypeError):
        return False
    if not salt or not expected:
        return False
    try:
        derived = hashlib.scrypt(
            password.encode(),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
            maxmem=SCRYPT_MAX_MEM,
        )
    except (ValueError, OverflowError):
        return False
    return hmac.compare_digest(derived, expected)


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    """A real hash used for unknown emails so login timing does not reveal accounts."""
    return hash_password("dummy-password-for-timing")


def new_session_token() -> str:
    """256 bits of entropy, URL-safe for use as a cookie value."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Only this hash is persisted; the raw token never touches the database."""
    return hashlib.sha256(token.encode()).hexdigest()
