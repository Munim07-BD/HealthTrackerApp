"""Encryption at rest for uploaded medical reports (AES-256-GCM).

Files on disk start with ``MAGIC`` followed by a 12-byte nonce and the
ciphertext. The key comes from ``FILE_ENCRYPTION_KEY`` when it is set;
otherwise one is generated once and kept in the upload folder, so it travels
with the files (e.g. the Docker uploads volume) and is never lost on a rebuild.
Files uploaded before encryption existed are still readable, and are encrypted
in place on start-up by ``encrypt_existing_files``.
"""

import base64
import logging
import os
import secrets
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings

logger = logging.getLogger(__name__)

MAGIC = b"HT26ENC1"
_NONCE_BYTES = 12
KEY_FILE_NAME = ".htrack26-file.key"


class FileDecryptionError(Exception):
    """The file is encrypted, but none of the known keys can open it."""


def _decode_key(value: str) -> bytes:
    key = base64.urlsafe_b64decode(value.strip() + "=" * (-len(value.strip()) % 4))
    if len(key) != 32:
        raise ValueError("FILE_ENCRYPTION_KEY must be 32 bytes, base64-encoded.")
    return key


def generate_key() -> str:
    """A new key in the format FILE_ENCRYPTION_KEY expects."""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")


def _key_file() -> Path:
    return settings.upload_dir / KEY_FILE_NAME


def _file_key(create: bool) -> bytes | None:
    path = _key_file()
    if path.is_file():
        return _decode_key(path.read_text(encoding="ascii"))
    if not create:
        return None
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    value = generate_key()
    # O_EXCL: if two workers race, only one key is ever written.
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return _decode_key(path.read_text(encoding="ascii"))
    with os.fdopen(fd, "w", encoding="ascii") as handle:
        handle.write(value)
    logger.warning(
        "Generated a report-file encryption key in %s. Set FILE_ENCRYPTION_KEY to keep the key "
        "outside the upload folder.", path,
    )
    return _decode_key(value)


def _keys(create: bool = False) -> list[bytes]:
    """The key to encrypt with comes first; every key that may have been used follows."""
    keys = []
    if settings.file_encryption_key:
        keys.append(_decode_key(settings.file_encryption_key))
    file_key = _file_key(create=create and not keys)
    if file_key is not None:
        keys.append(file_key)
    return keys


def is_encrypted(data: bytes) -> bool:
    return data.startswith(MAGIC)


def encrypt(data: bytes) -> bytes:
    key = _keys(create=True)[0]
    nonce = secrets.token_bytes(_NONCE_BYTES)
    return MAGIC + nonce + AESGCM(key).encrypt(nonce, data, MAGIC)


def decrypt(blob: bytes) -> bytes:
    if not is_encrypted(blob):
        return blob  # stored before encryption was added
    nonce = blob[len(MAGIC):len(MAGIC) + _NONCE_BYTES]
    ciphertext = blob[len(MAGIC) + _NONCE_BYTES:]
    for key in _keys():
        try:
            return AESGCM(key).decrypt(nonce, ciphertext, MAGIC)
        except InvalidTag:
            continue
    raise FileDecryptionError("The report file cannot be decrypted with the configured key.")


def read_file(path: Path) -> bytes:
    return decrypt(path.read_bytes())


def write_new_file(path: Path, data: bytes) -> None:
    """Encrypt ``data`` into a file that must not exist yet."""
    with path.open("xb") as destination:
        destination.write(encrypt(data))


def encrypt_existing_files() -> int:
    """Encrypt, in place, any report files saved before encryption existed."""
    folder = settings.upload_dir
    if not folder.is_dir():
        return 0
    changed = 0
    for path in folder.iterdir():
        if not path.is_file() or path.name.startswith("."):
            continue
        data = path.read_bytes()
        if is_encrypted(data):
            continue
        temporary = path.with_name(f".{path.name}.encrypting")
        temporary.write_bytes(encrypt(data))
        os.replace(temporary, path)
        changed += 1
    if changed:
        logger.info("Encrypted %d existing report file(s).", changed)
    return changed
