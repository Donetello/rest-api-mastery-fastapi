from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import new_refresh_token
from app.models.user import User
from app.repositories.refresh_tokens import RefreshTokenRepository
from tests.factories import PASSWORD
from tests.fakes import FakeEmailSender

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/users/me"
NEW_ACCOUNT = {"email": "ok@example.com", "password": "A-good-password-1", "full_name": "Ok"}


async def log_in(client: httpx.AsyncClient, user: User) -> dict:
    """Log in through the OAuth2 form (the field is called "username" but holds the e-mail)."""
    response = await client.post(LOGIN, data={"username": user.email, "password": PASSWORD})
    assert response.status_code == 200
    return response.json()


async def test_register_creates_the_account_and_sends_a_welcome_email(
    client: httpx.AsyncClient, email_sender: FakeEmailSender
):
    body = NEW_ACCOUNT | {"email": "New.Person@Example.com", "full_name": "Nina"}

    response = await client.post(REGISTER, json=body)

    assert response.status_code == 201
    created = response.json()
    assert created["email"] == "new.person@example.com"  # one spelling per person
    assert created["role"] == "user"
    assert "password" not in created and "hashed_password" not in created
    # With ASGITransport the background task has run before post() returns.
    assert [message["to"] for message in email_sender.sent] == ["new.person@example.com"]
    assert "Nina" in email_sender.sent[0]["body"]


async def test_register_twice_is_a_conflict(client: httpx.AsyncClient, user: User):
    response = await client.post(REGISTER, json=NEW_ACCOUNT | {"email": user.email})

    assert response.status_code == 409
    assert response.json()["type"].endswith("/conflict")


async def test_failed_registration_sends_no_email(
    client: httpx.AsyncClient, user: User, email_sender: FakeEmailSender
):
    await client.post(REGISTER, json=NEW_ACCOUNT | {"email": user.email})

    assert email_sender.sent == []


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"email": "not-an-address"}, "email"),
        ({"password": "short"}, "password"),
        ({"full_name": ""}, "full_name"),
        ({"password": "bad\x00password"}, "password"),
        ({"role": "admin"}, "role"),  # nobody makes themselves an admin through the API
    ],
)
async def test_register_rejects_bad_input(client: httpx.AsyncClient, changes: dict, field: str):
    response = await client.post(REGISTER, json=NEW_ACCOUNT | changes)

    assert response.status_code == 422
    assert field in [error["field"] for error in response.json()["errors"]]


async def test_login_returns_a_token_pair_that_opens_the_api(client: httpx.AsyncClient, user: User):
    pair = await log_in(client, user)

    assert pair["token_type"] == "bearer"
    assert pair["expires_in"] == 900
    me = await client.get(ME, headers={"Authorization": f"Bearer {pair['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == user.email


async def test_login_email_is_case_and_space_insensitive(client: httpx.AsyncClient, user: User):
    form = {"username": "  USER@example.com ", "password": PASSWORD}

    response = await client.post(LOGIN, data=form)

    assert response.status_code == 200


@pytest.mark.parametrize(
    "credentials",
    [
        {"username": "user@example.com", "password": "wrong-password"},
        {"username": "nobody@example.com", "password": PASSWORD},
    ],
    ids=["wrong password", "unknown e-mail"],
)
async def test_login_failure_looks_the_same_either_way(
    client: httpx.AsyncClient, user: User, credentials: dict
):
    response = await client.post(LOGIN, data=credentials)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["detail"] == "Incorrect email or password"


async def test_login_needs_the_form_fields(client: httpx.AsyncClient):
    response = await client.post(LOGIN, data={"username": "only@example.com"})

    assert response.status_code == 422


async def test_sixth_login_attempt_in_a_window_is_429(client: httpx.AsyncClient, user: User):
    email = user.email  # read now: a failed request rolls back, which expires the test's objects
    wrong = {"username": email, "password": "wrong-password"}
    for _ in range(5):
        assert (await client.post(LOGIN, data=wrong)).status_code == 401

    blocked = await client.post(LOGIN, data={"username": email, "password": PASSWORD})

    assert blocked.status_code == 429  # even the right password: attempts are counted, not judged
    assert blocked.json()["type"].endswith("/rate-limited")
    assert int(blocked.headers["retry-after"]) >= 1
    assert blocked.headers["x-ratelimit-limit"] == "5"
    assert blocked.headers["x-ratelimit-remaining"] == "0"


async def test_the_login_limit_starts_fresh_in_every_test(client: httpx.AsyncClient, user: User):
    response = await client.post(LOGIN, data={"username": user.email, "password": PASSWORD})

    assert response.status_code == 200
    assert response.headers["x-ratelimit-remaining"] == "4"


async def test_refresh_rotates_the_token(client: httpx.AsyncClient, user: User):
    first = await log_in(client, user)

    response = await client.post(REFRESH, json={"refresh_token": first["refresh_token"]})

    assert response.status_code == 200
    second = response.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert second["access_token"] != first["access_token"]
    again = await client.post(REFRESH, json={"refresh_token": second["refresh_token"]})
    assert again.status_code == 200  # the new one works, once


async def test_reusing_a_refresh_token_signs_every_session_out(
    client: httpx.AsyncClient, user: User
):
    first = await log_in(client, user)
    rotated = (await client.post(REFRESH, json={"refresh_token": first["refresh_token"]})).json()

    replay = await client.post(REFRESH, json={"refresh_token": first["refresh_token"]})

    assert replay.status_code == 401
    assert "already used" in replay.json()["detail"]
    # The replay also killed the token the real user got from the rotation.
    after = await client.post(REFRESH, json={"refresh_token": rotated["refresh_token"]})
    assert after.status_code == 401


async def test_an_expired_refresh_token_is_401(
    client: httpx.AsyncClient, session: AsyncSession, user: User
):
    value, stored_hash = new_refresh_token()
    yesterday = datetime.now(UTC) - timedelta(days=1)
    await RefreshTokenRepository(session).add(user.id, stored_hash, yesterday)
    await session.commit()

    response = await client.post(REFRESH, json={"refresh_token": value})

    assert response.status_code == 401
    assert response.json()["detail"] == "Refresh token expired"


@pytest.mark.parametrize(
    ("token", "status"),
    [("A" * 43, 401), ("has spaces and !", 422), ("x" * 201, 422)],
    ids=["unknown token", "wrong characters", "too long"],
)
async def test_refresh_rejects_bad_tokens(client: httpx.AsyncClient, token: str, status: int):
    response = await client.post(REFRESH, json={"refresh_token": token})

    assert response.status_code == status


async def test_logout_revokes_the_refresh_token(client: httpx.AsyncClient, user: User):
    pair = await log_in(client, user)
    body = {"refresh_token": pair["refresh_token"]}

    out = await client.post(LOGOUT, json=body)
    again = await client.post(LOGOUT, json=body)
    refresh = await client.post(REFRESH, json=body)

    assert out.status_code == 204
    assert again.status_code == 204  # already out: still a success
    assert refresh.status_code == 401


async def test_logout_with_an_unknown_token_is_401(client: httpx.AsyncClient):
    response = await client.post(LOGOUT, json={"refresh_token": "B" * 43})

    assert response.status_code == 401


async def test_current_user_needs_a_token(client: httpx.AsyncClient):
    response = await client.get(ME)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_current_user_with_a_garbage_token_is_401(client: httpx.AsyncClient):
    response = await client.get(ME, headers={"Authorization": "Bearer not.a.token"})

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired token"


async def test_a_token_for_a_deleted_account_is_401(
    auth_client: httpx.AsyncClient, user: User, session: AsyncSession
):
    await session.delete(user)
    await session.commit()

    response = await auth_client.get(ME)

    assert response.status_code == 401


async def test_admin_list_is_for_admins_only(
    auth_client: httpx.AsyncClient, admin_client: httpx.AsyncClient, client: httpx.AsyncClient
):
    as_admin = await admin_client.get("/api/v1/admin/users")
    as_user = await auth_client.get("/api/v1/admin/users")
    anonymous = await client.get("/api/v1/admin/users")

    assert as_admin.status_code == 200
    assert {row["email"] for row in as_admin.json()} == {"user@example.com", "admin@example.com"}
    assert as_user.status_code == 403
    assert as_user.json()["type"].endswith("/forbidden")
    assert anonymous.status_code == 401
