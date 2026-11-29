"""Passwords and tokens: hashing, signing and checking. Nothing here touches the database."""

import hashlib
import secrets

from app.config import get_settings


def access_token_lifetime() -> int:
    """Seconds an access token is valid: ACCESS_TOKEN_SECONDS if set, else the minutes."""
    settings = get_settings()
    if settings.access_token_seconds is not None:
        return settings.access_token_seconds
    return settings.access_token_minutes * 60


def hash_refresh_token(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def new_refresh_token() -> tuple[str, str]:
    """A random opaque value for the client, and its SHA-256 hash for the database."""
    value = secrets.token_urlsafe(32)
    return value, hash_refresh_token(value)
