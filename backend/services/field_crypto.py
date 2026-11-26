# /app/backend/services/field_crypto.py
# Encryption at rest for sensitive personal data (Nigeria Data Protection Act 2023):
# NIN, driver's licence number, bank account number.
#
# Columns declared as EncryptedString(...) are encrypted with Fernet (AES-128-CBC +
# HMAC-SHA256) on write and decrypted on read, transparently to the rest of the code.
# Stored form: "enc:v1:<fernet token>". Values written before encryption existed
# (no prefix) are still readable and get encrypted the next time they are saved.
#
# Keys:
#   FIELD_ENCRYPTION_KEY       current key (Fernet, urlsafe base64, 32 bytes). REQUIRED in production.
#                              Generate: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
#   FIELD_ENCRYPTION_OLD_KEYS  optional comma-separated previous keys, for rotation (decrypt only).
# Losing the key makes encrypted fields unreadable — back it up in your secret manager.
#
# Encrypted columns can't be searched/compared in SQL (every write uses a fresh IV).

from __future__ import annotations

import base64
import hashlib
import logging
import os

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from sqlalchemy.types import String, TypeDecorator

logger = logging.getLogger("strapq")

PREFIX = "enc:v1:"
_fernet: MultiFernet | None = None


def _load_keys() -> list[bytes]:
    keys = []
    current = os.environ.get("FIELD_ENCRYPTION_KEY", "").strip()
    if current:
        keys.append(current.encode())
    else:
        env = os.environ.get("ENVIRONMENT", "development").lower()
        if env == "production":
            raise RuntimeError("FIELD_ENCRYPTION_KEY must be set when ENVIRONMENT=production "
                               "(encrypts NIN / licence / bank account numbers at rest)")
        # Development only: deterministic key derived from SECRET_KEY so local data stays readable
        seed = os.environ.get("SECRET_KEY", "strapq-dev-secret-key")
        keys.append(base64.urlsafe_b64encode(hashlib.sha256(f"field-crypto:{seed}".encode()).digest()))
        logger.warning("FIELD_ENCRYPTION_KEY not set — using a development key derived from SECRET_KEY")
    for old in os.environ.get("FIELD_ENCRYPTION_OLD_KEYS", "").split(","):
        if old.strip():
            keys.append(old.strip().encode())
    return keys


def _get() -> MultiFernet:
    global _fernet
    if _fernet is None:
        _fernet = MultiFernet([Fernet(k) for k in _load_keys()])
    return _fernet


def reset_keys_for_tests() -> None:
    global _fernet
    _fernet = None


def is_encrypted(value) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def encrypt(value: str | None) -> str | None:
    if value is None or value == "" or is_encrypted(value):
        return value
    return PREFIX + _get().encrypt(str(value).encode()).decode()


def decrypt(value: str | None) -> str | None:
    if not is_encrypted(value):
        return value          # None, empty, or legacy plaintext
    try:
        return _get().decrypt(value[len(PREFIX):].encode()).decode()
    except InvalidToken:
        logger.error("Could not decrypt a protected field — wrong or missing FIELD_ENCRYPTION_KEY?")
        return None


def mask(value: str | None, keep: int = 4) -> str | None:
    """'12345678901' → '*******8901' (for anything shown outside admin review)."""
    if not value:
        return None
    value = str(value)
    return "*" * max(0, len(value) - keep) + value[-keep:]


class EncryptedString(TypeDecorator):
    """A String column whose contents are Fernet-encrypted at rest."""
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return encrypt(value)

    def process_result_value(self, value, dialect):
        return decrypt(value)

