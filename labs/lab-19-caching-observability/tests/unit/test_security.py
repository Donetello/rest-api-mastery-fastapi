"""Passwords and tokens, with no database and no HTTP: plain functions in, plain values out."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.config import get_settings
from app.core.errors import UnauthorizedError
from app.core.security import (
    ALGORITHM,
    access_token_lifetime,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)


def sign(claims: dict, key: str | None = None, algorithm: str = ALGORITHM) -> str:
    return jwt.encode(claims, key or get_settings().secret_key, algorithm=algorithm)


def test_a_hash_is_not_the_password_and_differs_every_time():
    first, second = hash_password("Secret-1234"), hash_password("Secret-1234")

    assert first != "Secret-1234" and first.startswith("$argon2")
    assert first != second  # a random salt per hash


def test_a_token_carries_who_and_until_when():
    before = datetime.now(UTC).replace(microsecond=0)

    claims = decode_access_token(create_access_token(42, "admin"))

    assert (claims["sub"], claims["role"]) == ("42", "admin")
    expires = datetime.fromtimestamp(claims["exp"], UTC)
    assert expires - before >= timedelta(seconds=access_token_lifetime())
    assert expires - before <= timedelta(seconds=access_token_lifetime() + 2)


def test_two_tokens_made_in_the_same_second_still_differ():
    assert create_access_token(1, "user") != create_access_token(1, "user")


def test_the_lifetime_comes_from_the_settings(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(get_settings(), "access_token_seconds", None)
    monkeypatch.setattr(get_settings(), "access_token_minutes", 2)

    assert access_token_lifetime() == 120


def test_an_expired_token_is_refused():
    past = datetime.now(UTC) - timedelta(seconds=5)

    with pytest.raises(UnauthorizedError, match="Invalid or expired token"):
        decode_access_token(sign({"sub": "1", "exp": past}))


def test_a_tampered_token_is_refused():
    header, payload, signature = create_access_token(1, "user").split(".")
    forged = sign({"sub": "1", "role": "admin", "exp": datetime.now(UTC) + timedelta(hours=1)})
    forged_payload = forged.split(".")[1]

    with pytest.raises(UnauthorizedError):
        decode_access_token(
            f"{header}.{forged_payload}.{signature}"
        )  # a new payload, the old signature
    with pytest.raises(UnauthorizedError):
        decode_access_token(f"{header}.{payload}.{signature[:-3]}abc")  # a damaged signature


def test_a_token_signed_with_another_key_is_refused():
    expires = datetime.now(UTC) + timedelta(hours=1)

    with pytest.raises(UnauthorizedError):
        decode_access_token(sign({"sub": "1", "exp": expires}, key="another-key-" + "x" * 32))


def test_an_unsigned_token_is_refused():
    expires = datetime.now(UTC) + timedelta(hours=1)
    unsigned = jwt.encode({"sub": "1", "exp": expires}, key=None, algorithm="none")

    with pytest.raises(UnauthorizedError):
        decode_access_token(unsigned)


@pytest.mark.parametrize("missing", ["sub", "exp"])
def test_a_token_without_a_required_claim_is_refused(missing: str):
    claims = {"sub": "1", "exp": datetime.now(UTC) + timedelta(hours=1)}
    del claims[missing]

    with pytest.raises(UnauthorizedError):
        decode_access_token(sign(claims))


def test_garbage_is_refused():
    with pytest.raises(UnauthorizedError):
        decode_access_token("definitely not a token")


def test_a_refresh_token_is_random_and_only_its_hash_is_stored():
    value, stored = new_refresh_token()
    other_value, other_stored = new_refresh_token()

    assert value != other_value and stored != other_stored
    assert stored == hash_refresh_token(value)
    assert value not in stored and len(stored) == 64


def test_a_password_verifies_against_its_own_hash_only():
    hashed = hash_password("Correct-horse-1")

    assert verify_password("Correct-horse-1", hashed)
    assert not verify_password("correct-horse-1", hashed)
