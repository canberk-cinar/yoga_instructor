"""Encryption at rest for sensitive uploads (trainer ID documents, certificates, national ID numbers).

Fernet = AES-128-CBC + HMAC-SHA256 with a timestamp; tampering is detected on decrypt."""

from __future__ import annotations

import base64
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from src.config import get_settings

__all__ = ["InvalidToken", "decrypt", "encrypt"]


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    settings = get_settings()
    if settings.document_encryption_key is not None:
        return Fernet(settings.document_encryption_key.get_secret_value().encode())
    if settings.env == "prod":
        raise RuntimeError("YOGA_DOCUMENT_ENCRYPTION_KEY is required in prod")
    # dev / test: a key derived from the JWT secret (stable across restarts, never used in prod)
    raw = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"forma-documents").derive(
        settings.jwt_secret_key.get_secret_value().encode()
    )
    return Fernet(base64.urlsafe_b64encode(raw))


def encrypt(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt(token: bytes) -> bytes:
    """Raises InvalidToken when the data was altered or the key changed."""
    return _fernet().decrypt(token)


def check_ready() -> None:
    """Called at startup so a missing prod key fails the boot, not the first upload."""
    _fernet()
