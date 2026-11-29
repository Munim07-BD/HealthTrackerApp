"""Password hashing and token helpers (pure functions, no I/O)."""

import hashlib
import hmac
import secrets
from datetime import datetime, timezone

_SCRYPT_PARAMS = {"n": 2**14, "r": 8, "p": 1, "dklen": 64}


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT_PARAMS)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${_scrypt(password, salt).hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, salt_hex, hash_hex = stored_hash.split("$")
        if algorithm != "scrypt":
            return False
        actual = _scrypt(password, bytes.fromhex(salt_hex))
        return hmac.compare_digest(actual, bytes.fromhex(hash_hex))
    except (ValueError, TypeError):
        return False


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Sessions store only this hash, never the raw token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    """Treat naive datetimes (e.g. from SQLite) as UTC."""
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
