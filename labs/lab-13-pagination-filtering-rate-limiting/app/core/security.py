"""Passwords and tokens: hashing, signing and checking. Nothing here touches the database."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.config import get_settings
from app.core.errors import UnauthorizedError

ALGORITHM = "HS256"
password_hasher = PasswordHash.recommended()  # Argon2id, with the library's current parameters
# Checked against when the e-mail is unknown, so that path costs as much time as a wrong password.
DUMMY_HASH = password_hasher.hash("no-account-has-this-password")


def hash_password(plain: str) -> str:
    return password_hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return password_hasher.verify(plain, hashed)  # argon2 compares in constant time


def access_token_lifetime() -> int:
    """Seconds an access token is valid: ACCESS_TOKEN_SECONDS if set, else the minutes."""
    settings = get_settings()
    if settings.access_token_seconds is not None:
        return settings.access_token_seconds
    return settings.access_token_minutes * 60


def create_access_token(user_id: int, role: str) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),  # the JWT standard says the subject is a string
        "role": role,
        "iat": now,
        "exp": now + timedelta(seconds=access_token_lifetime()),
        "jti": uuid.uuid4().hex,  # a unique id: two tokens issued in the same second still differ
    }
    return jwt.encode(claims, get_settings().secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(
            token,
            get_settings().secret_key,
            algorithms=[ALGORITHM],  # only ours: never "none", never what the token's header says
            options={"require": ["exp", "sub"]},
        )
    except jwt.InvalidTokenError:  # bad signature, expired, malformed, claim missing
        raise UnauthorizedError("Invalid or expired token") from None


def hash_refresh_token(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def new_refresh_token() -> tuple[str, str]:
    """A random opaque value for the client, and its SHA-256 hash for the database."""
    value = secrets.token_urlsafe(32)
    return value, hash_refresh_token(value)
