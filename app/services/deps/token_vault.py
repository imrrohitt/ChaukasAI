"""Encrypt GitHub tokens before they reach the database. Plain tokens are never stored or returned."""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from config.settings import get_settings


class VaultError(Exception):
    status = 500


def _cipher() -> Fernet:
    settings = get_settings()
    secret = settings.TOKEN_ENCRYPTION_KEY
    if not secret:
        if settings.APP_ENV == "production":
            raise VaultError("TOKEN_ENCRYPTION_KEY is not configured")
        secret = settings.SECRET_KEY
    key = hashlib.sha256(b"chaukas-github-token:" + secret.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(token: str) -> str:
    return _cipher().encrypt(token.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return _cipher().decrypt(value.encode()).decode()
    except InvalidToken:
        raise VaultError("This saved token can no longer be read (the encryption key changed). Add it again.") from None
