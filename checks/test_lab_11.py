"""Lab 11: authentication: register, log in with the OAuth2 password form, JWT access tokens,
rotating refresh tokens with reuse detection, and logout."""

import asyncio
import base64
import json
import statistics
import time
import uuid
from datetime import UTC, datetime, timedelta

import asyncpg
import httpx
import jwt

from harness import lab_dir, run_in_lab
from helpers import auth_headers, problem, register

LAB = 11
TYPE_UNAUTHORIZED = "https://taskapi.example/problems/unauthorized"
USER_READ_FIELDS = {"id", "email", "full_name", "created_at"}
PASSWORD = "Password123!"


def fake_key() -> str:
    """The obviously fake SECRET_KEY the lab ships in .env.example (the check runs with that file)."""
    for line in (lab_dir(LAB) / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.startswith("SECRET_KEY="):
            return line.removeprefix("SECRET_KEY=")
    raise AssertionError("no SECRET_KEY in .env.example")


def sql(lab_env: dict[str, str], query: str, *args) -> list:
    """Run one statement directly against the lab's PostgreSQL (the dummy credentials of compose.yaml)."""

    async def run():
        connection = await asyncpg.connect(
            host="127.0.0.1", port=int(lab_env["DB_PORT"]), user="taskapi", password="taskapi", database="taskapi"
        )
        try:
            return await connection.fetch(query, *args)
        finally:
            await connection.close()

    return asyncio.run(run())


def new_email() -> str:
    return f"user-{uuid.uuid4().hex[:12]}@example.com"


def new_user(api: httpx.Client) -> dict:
    return register(api, new_email())


def login(api: httpx.Client, email: str, password: str = PASSWORD) -> httpx.Response:
    return api.post("/api/v1/auth/login", data={"username": email, "password": password})


def token_pair(api: httpx.Client, email: str) -> dict:
    resp = login(api, email)
    assert resp.status_code == 200, resp.text
    return resp.json()


def refresh(api: httpx.Client, refresh_token: str) -> httpx.Response:
    return api.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})


def logout(api: httpx.Client, refresh_token: str) -> httpx.Response:
    return api.post("/api/v1/auth/logout", json={"refresh_token": refresh_token})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def assert_unauthorized(resp: httpx.Response) -> dict:
    body = problem(resp)
    assert resp.status_code == 401, resp.text
    assert body["type"] == TYPE_UNAUTHORIZED
    assert body["title"] == "Unauthorized"
    assert body["status"] == 401
    assert resp.headers.get("www-authenticate") == "Bearer"
    return body


def claims_for(user_id: int, **overrides) -> dict:
    now = datetime.now(UTC)
    claims = {"sub": str(user_id), "role": "user", "iat": now, "exp": now + timedelta(minutes=5),
              "jti": uuid.uuid4().hex}
    return {**claims, **overrides}


def test_register_returns_201_without_password_fields(api):
    email = new_email()
    resp = api.post("/api/v1/auth/register",
                    json={"email": email.upper(), "password": "Hunter2-secret", "full_name": "New User"})
    assert resp.status_code == 201, resp.text
    user = resp.json()
    assert set(user) == USER_READ_FIELDS
    assert user["email"] == email  # trimmed and lower-cased, as in lab 9
    assert "password" not in resp.text and "Hunter2-secret" not in resp.text and "argon2" not in resp.text
    # Lab 9's temporary route is gone: /auth/register is the only way to make an account.
    assert api.post("/api/v1/users", json={"email": new_email(), "full_name": "X"}).status_code == 404


def test_duplicate_register_409(api):
    email = new_email()
    register(api, email)
    resp = api.post("/api/v1/auth/register",
                    json={"email": email.upper(), "password": "Another-pass1", "full_name": "Again"})
    body = problem(resp)
    assert resp.status_code == 409
    assert body["detail"] == "Email already registered"


def test_weak_password_422(api):
    for password in ("hunter7", "x" * 129):  # 7 characters, and one more than the contract's 128
        resp = api.post("/api/v1/auth/register",
                        json={"email": new_email(), "password": password, "full_name": "Weak"})
        body = problem(resp)
        assert resp.status_code == 422, resp.text
        assert [error["field"] for error in body["errors"]] == ["password"]
        assert password not in resp.text  # never echoed back
    assert register(api, new_email(), password="12345678")["id"] > 0  # exactly 8 is enough
    assert register(api, new_email(), password="y" * 128)["id"] > 0  # and 128 is allowed


def test_login_returns_token_pair_with_expires_in_900(api):
    user = new_user(api)
    pair = token_pair(api, user["email"])
    assert set(pair) == {"access_token", "refresh_token", "token_type", "expires_in"}
    assert pair["token_type"] == "bearer"
    assert pair["expires_in"] == 900
    claims = jwt.decode(pair["access_token"], fake_key(), algorithms=["HS256"])
    assert set(claims) == {"sub", "role", "exp", "iat", "jti"}
    assert claims["sub"] == str(user["id"])
    assert claims["exp"] - claims["iat"] == 900
    assert pair["refresh_token"].count(".") == 0  # opaque, not a JWT
    me = api.get("/api/v1/users/me", headers=bearer(pair["access_token"]))
    assert me.status_code == 200, me.text
    assert me.json() == user
    # The e-mail in the form is matched the way registration stored it.
    assert login(api, "  " + user["email"].upper()).status_code == 200


def test_login_wrong_password_and_unknown_user_look_identical(api):
    user = new_user(api)
    wrong = login(api, user["email"], "Wrong-password1")
    unknown = login(api, new_email(), "Wrong-password1")
    assert assert_unauthorized(wrong) == assert_unauthorized(unknown)
    assert wrong.headers["content-type"] == unknown.headers["content-type"]

    # An unknown e-mail still pays for a password check, so the time does not give it away.
    # The two kinds alternate, so a change in machine load affects both sides alike.
    def seconds(email: str) -> float:
        started = time.perf_counter()
        assert login(api, email, "Wrong-password1").status_code == 401
        return time.perf_counter() - started

    known, unknown = [], []
    for _ in range(5):
        known.append(seconds(user["email"]))
        unknown.append(seconds(new_email()))
    known_time, unknown_time = statistics.median(known), statistics.median(unknown)
    assert unknown_time > known_time * 0.5, (known_time, unknown_time)


def test_me_requires_token_401(api):
    body = assert_unauthorized(api.get("/api/v1/users/me"))
    assert body["instance"] == "/api/v1/users/me"
    # Every task route, and the user's task list, now needs a token too (not yet owner-scoped).
    for method, path in (("GET", "/api/v1/tasks"), ("POST", "/api/v1/tasks"), ("GET", "/api/v1/tasks/1"),
                         ("PUT", "/api/v1/tasks/1"), ("PATCH", "/api/v1/tasks/1"),
                         ("DELETE", "/api/v1/tasks/1"), ("GET", "/api/v1/users/1/tasks")):
        assert_unauthorized(api.request(method, path, json={"title": "x", "owner_id": 1}))
    user = new_user(api)
    headers = auth_headers(api, user["email"])
    created = api.post("/api/v1/tasks", json={"title": "Mine", "owner_id": user["id"]}, headers=headers)
    assert created.status_code == 201, created.text
    assert api.get(f"/api/v1/users/{user['id']}/tasks", headers=headers).json() == [created.json()]


def test_garbage_token_401_problem(api):
    for token in ("not-a-jwt", "a.b.c", "Zm9v.YmFy.YmF6", "x" * 5000):
        body = assert_unauthorized(api.get("/api/v1/users/me", headers=bearer(token)))
        assert token not in json.dumps(body)
    assert_unauthorized(api.get("/api/v1/users/me", headers={"Authorization": "Basic dXNlcjpwYXNz"}))


def test_token_signed_with_other_key_401(api):
    user = new_user(api)
    forged = jwt.encode(claims_for(user["id"]), "another-key-that-is-long-enough-000000", algorithm="HS256")
    assert_unauthorized(api.get("/api/v1/users/me", headers=bearer(forged)))
    genuine = jwt.encode(claims_for(user["id"]), fake_key(), algorithm="HS256")  # the same, with our key
    assert api.get("/api/v1/users/me", headers=bearer(genuine)).status_code == 200


def test_signed_token_with_bad_subject_401(api):
    # Signed with the right key, but the subject is not a user id the database can hold: 401, never 500.
    for subject in ("abc", "", "0", "01", "-1", "1.5", "99999999999", "2147483648", "9" * 5000, "١"):
        token = jwt.encode(claims_for(1, sub=subject), fake_key(), algorithm="HS256")
        assert_unauthorized(api.get("/api/v1/users/me", headers=bearer(token)))
    token = jwt.encode(claims_for(1, sub="2147483647"), fake_key(), algorithm="HS256")
    assert_unauthorized(api.get("/api/v1/users/me", headers=bearer(token)))  # the largest id: no such user


def test_expired_access_token_401(api):
    user = new_user(api)
    past = datetime.now(UTC) - timedelta(minutes=1)
    expired = jwt.encode(claims_for(user["id"], iat=past - timedelta(minutes=15), exp=past), fake_key(),
                         algorithm="HS256")
    assert_unauthorized(api.get("/api/v1/users/me", headers=bearer(expired)))
    for missing in ("exp", "sub"):  # a token without an expiry or a subject is not accepted either
        claims = claims_for(user["id"])
        del claims[missing]
        token = jwt.encode(claims, fake_key(), algorithm="HS256")
        assert_unauthorized(api.get("/api/v1/users/me", headers=bearer(token)))


def test_alg_none_token_rejected(api):
    user = new_user(api)

    def part(data: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    claims = claims_for(user["id"])
    claims["iat"], claims["exp"] = int(claims["iat"].timestamp()), int(claims["exp"].timestamp())
    for alg in ("none", "None", "NONE"):
        unsigned = f"{part({'alg': alg, 'typ': 'JWT'})}.{part(claims)}."
        assert_unauthorized(api.get("/api/v1/users/me", headers=bearer(unsigned)))
    unsigned = jwt.encode(claims, None, algorithm="none")
    assert_unauthorized(api.get("/api/v1/users/me", headers=bearer(unsigned)))


def test_refresh_rotates_and_old_token_stops_working(api):
    user = new_user(api)
    first = token_pair(api, user["email"])
    resp = refresh(api, first["refresh_token"])
    assert resp.status_code == 200, resp.text
    second = resp.json()
    assert set(second) == {"access_token", "refresh_token", "token_type", "expires_in"}
    assert second["refresh_token"] != first["refresh_token"]
    assert second["access_token"] != first["access_token"]
    assert api.get("/api/v1/users/me", headers=bearer(second["access_token"])).json() == user
    assert_unauthorized(refresh(api, first["refresh_token"]))


def test_reusing_rotated_refresh_token_revokes_family(api, lab_env):
    user = new_user(api)
    stolen = token_pair(api, user["email"])
    other_device = token_pair(api, user["email"])
    rotated = refresh(api, stolen["refresh_token"]).json()
    assert_unauthorized(refresh(api, stolen["refresh_token"]))  # the replay: someone kept the old one
    # Every live refresh token of that user was revoked, and the revocation survived the 401.
    assert_unauthorized(refresh(api, rotated["refresh_token"]))
    assert_unauthorized(refresh(api, other_device["refresh_token"]))
    live = sql(lab_env, "SELECT count(*) FROM refresh_tokens WHERE user_id = $1 AND revoked_at IS NULL", user["id"])
    assert live[0]["count"] == 0
    assert token_pair(api, user["email"])["refresh_token"]  # logging in again still works


def test_logout_revokes_refresh_token(api, lab_env):
    user = new_user(api)
    pair = token_pair(api, user["email"])
    resp = logout(api, pair["refresh_token"])
    assert resp.status_code == 204, resp.text
    assert resp.content == b""
    assert logout(api, pair["refresh_token"]).status_code == 204  # idempotent
    assert_unauthorized(logout(api, "unknown-but-well-shaped-token-0123456789abcdef"))
    assert_unauthorized(refresh(api, pair["refresh_token"]))
    rows = sql(lab_env, "SELECT revoked_at FROM refresh_tokens WHERE user_id = $1", user["id"])
    assert len(rows) == 1 and rows[0]["revoked_at"] is not None
    for bad in ("", "has spaces in it", "a\u0000b"):  # not the shape of a refresh token: 422, never 500
        assert logout(api, bad).status_code == 422
        assert refresh(api, bad).status_code == 422


def test_password_stored_as_argon2_hash(api, lab_env):
    user = new_user(api)
    rows = sql(lab_env, "SELECT hashed_password FROM users WHERE id = $1", user["id"])
    stored = rows[0]["hashed_password"]
    assert stored.startswith("$argon2")
    assert PASSWORD not in stored
    pair = token_pair(api, user["email"])
    tokens = [row["token_hash"] for row in sql(lab_env, "SELECT token_hash FROM refresh_tokens")]
    assert pair["refresh_token"] not in tokens  # only the SHA-256 hash of a refresh token is stored
    assert all(len(token) == 64 for token in tokens)


def test_401_has_www_authenticate_bearer(api):
    user = new_user(api)
    assert_unauthorized(api.get("/api/v1/users/me"))  # no token: the framework's own 401
    assert_unauthorized(api.get("/api/v1/users/me", headers=bearer("garbage")))  # ours
    assert_unauthorized(login(api, user["email"], "Wrong-password1"))
    assert_unauthorized(refresh(api, "unknown-but-well-shaped-token-0123456789abcdef"))


def test_expired_refresh_token_and_deleted_user_401(api, lab_env):
    user = new_user(api)
    pair = token_pair(api, user["email"])
    sql(lab_env, "UPDATE refresh_tokens SET expires_at = now() - interval '1 minute' WHERE user_id = $1",
        user["id"])
    assert_unauthorized(refresh(api, pair["refresh_token"]))
    other = new_user(api)
    other_pair = token_pair(api, other["email"])
    sql(lab_env, "DELETE FROM users WHERE id = $1", other["id"])
    assert_unauthorized(api.get("/api/v1/users/me", headers=bearer(other_pair["access_token"])))
    assert_unauthorized(refresh(api, other_pair["refresh_token"]))


def test_bad_login_input_is_4xx(api):
    for username in ("a\u0000b@example.com", "x" * 5000, ""):
        assert login(api, username, "Wrong-password1").status_code in (401, 422)
    assert api.post("/api/v1/auth/login", json={"username": "a", "password": "b"}).status_code == 422
    raw = '{"email": "%s", "password": "pass\\ud800word", "full_name": "Odd"}' % new_email()
    resp = api.post("/api/v1/auth/register", content=raw, headers={"content-type": "application/json"})
    assert resp.status_code == 422


SETTINGS_SCRIPT = '''
import os
from pydantic import ValidationError
from app.config import Settings
for value in (None, "too-short-0123456789"):
    if value is None:
        os.environ.pop("SECRET_KEY", None)
        os.remove(".env")
    else:
        os.environ["SECRET_KEY"] = value
    try:
        Settings()
        print("STARTED")
    except ValidationError as error:
        print(repr(str(error)))
os.environ["SECRET_KEY"] = "a-valid-fake-key-that-is-long-enough-0000"
os.environ["ACCESS_TOKEN_SECONDS"] = "0"
try:
    Settings()
    print("STARTED")
except ValidationError as error:
    print(repr(str(error)))
'''


def test_app_refuses_to_start_without_a_strong_secret_key():
    result = run_in_lab(LAB, ["uv", "run", "python", "-c", SETTINGS_SCRIPT], with_services=False)
    assert result.returncode == 0, result.stdout + result.stderr
    missing, short, zero = result.stdout.strip().splitlines()[-3:]
    assert "secret_key" in missing and "required" in missing.lower()
    assert "secret_key" in short and "32" in short
    assert "too-short-0123456789" not in short  # the rejected value is not printed
    assert "access_token_seconds" in zero and "greater than 0" in zero
