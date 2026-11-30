"""Lab 10: error handling: every error is an RFC 9457 problem document, and nothing internal leaks."""

import json
import uuid
from http import HTTPStatus

import httpx

from harness import lab_dir, run_in_lab
from helpers import problem

LAB = 10
TYPE_BASE = "https://taskapi.example/problems/"
MEMBERS = {"type", "title", "status", "detail", "instance"}
UNKNOWN = 2_147_483_647

# Runs inside a temporary copy of the lab, with no database: the error classes the later labs
# use (401, 403, 429), the fallback for a database error nobody handled, and the log line of an
# unexpected failure. It drives the app through the plain ASGI interface, so it needs no extra library.
UNIT_SCRIPT = '''
import asyncio, json, logging
from fastapi import FastAPI
from sqlalchemy.exc import IntegrityError
from app.core.errors import ForbiddenError, RateLimitedError, UnauthorizedError, register_error_handlers

class Original(Exception):
    def __init__(self, sqlstate):
        super().__init__("database says no: secret detail")
        self.sqlstate = sqlstate

logged = []
class Collect(logging.Handler):
    def emit(self, record):
        logged.append(logging.Formatter().format(record))
logging.getLogger("app.errors").addHandler(Collect())

app = FastAPI()
register_error_handlers(app)

@app.get("/unauthorized")
async def unauthorized():
    raise UnauthorizedError("Sign in first.")

@app.get("/forbidden")
async def forbidden():
    raise ForbiddenError("Not yours.")

@app.get("/rate-limited")
async def rate_limited():
    raise RateLimitedError("Slow down.", retry_after=7)

@app.get("/unique")
async def unique():
    raise IntegrityError("INSERT ...", {}, Original("23505"))

@app.get("/other-constraint")
async def other_constraint():
    raise IntegrityError("INSERT ...", {}, Original("23503"))

async def call(path):
    sent = []
    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}
    async def send(message):
        sent.append(message)
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
             "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "",
             "scheme": "http", "headers": [], "server": ("test", 80), "client": ("test", 1)}
    try:
        await app(scope, receive, send)
    except Exception:
        pass  # Starlette re-raises an unexpected error after it has sent the 500 response
    start = next(m for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    headers = {k.decode(): v.decode() for k, v in start["headers"]}
    return {"status": start["status"], "headers": headers, "body": json.loads(body)}

async def main():
    result = {}
    for path in ("/unauthorized", "/forbidden", "/rate-limited", "/unique", "/other-constraint"):
        result[path] = await call(path)
    result["logged"] = logged
    print(json.dumps(result))

asyncio.run(main())
'''


def assert_problem(resp: httpx.Response, status: int, slug: str, path: str) -> dict:
    """The five members, the right status everywhere, the standard title, and the failing path."""
    body = problem(resp)
    assert resp.status_code == status, resp.text
    assert MEMBERS <= set(body), body
    assert body["status"] == status
    assert body["title"] == HTTPStatus(status).phrase
    assert body["type"] == TYPE_BASE + slug
    assert body["instance"] == path
    assert isinstance(body["detail"], str) and body["detail"]
    return body


def create_user(api: httpx.Client) -> dict:
    body = {"email": f"user-{uuid.uuid4().hex[:12]}@example.com", "full_name": "Check User"}
    resp = api.post("/api/v1/users", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_404_is_problem_json(api):
    path = f"/api/v1/tasks/{UNKNOWN}"
    body = assert_problem(api.get(path), 404, "not-found", path)
    assert body["detail"] == "Task not found"
    for method in (api.put, api.patch):
        assert_problem(method(path, json={"title": "x", "owner_id": 1}), 404, "not-found", path)
    assert_problem(api.delete(path), 404, "not-found", path)
    path = f"/api/v1/users/{UNKNOWN}/tasks"
    body = assert_problem(api.get(path), 404, "not-found", path)
    assert body["detail"] == "User not found"


def test_validation_error_lists_fields(api):
    owner = create_user(api)["id"]
    marker = "hunter2-" + "x" * 210  # too long for a title, and easy to spot if it were echoed
    path = "/api/v1/tasks"
    resp = api.post(path, json={"title": marker, "owner_id": "abc", "colour": "red"})
    body = assert_problem(resp, 422, "validation-error", path)
    errors = body["errors"]
    assert {error["field"] for error in errors} == {"title", "owner_id", "colour"}  # no "body." prefix
    assert all(set(error) == {"field", "message"} for error in errors)
    assert all(error["message"] for error in errors)
    assert "hunter2" not in resp.text  # the raw input is never echoed back
    bad_date = api.post(path, json={"title": "ok", "owner_id": owner, "due_date": "not-a-date"})
    assert [e["field"] for e in assert_problem(bad_date, 422, "validation-error", path)["errors"]] == ["due_date"]
    missing = api.post(path, json={"owner_id": owner})
    assert [e["field"] for e in assert_problem(missing, 422, "validation-error", path)["errors"]] == ["title"]
    query = assert_problem(api.get(path, params={"status": "banana"}), 422, "validation-error", path)
    assert [e["field"] for e in query["errors"]] == ["query.status"]
    bad_path = "/api/v1/tasks/abc"
    bad_id = assert_problem(api.get(bad_path), 422, "validation-error", bad_path)
    assert [e["field"] for e in bad_id["errors"]] == ["path.task_id"]
    broken = api.post(path, content="{not json", headers={"content-type": "application/json"})
    assert [e["field"] for e in assert_problem(broken, 422, "validation-error", path)["errors"]] == ["body"]


def test_validation_survives_nul_and_lone_surrogates(api):
    path = "/api/v1/users"
    email = f"{uuid.uuid4().hex[:12]}@example.com"
    for escaped in ("a\\u0000b", "a\\ud800b"):  # as raw JSON text: the client library would refuse them
        raw = '{"email": "%s", "full_name": "%s"}' % (email, escaped)
        resp = api.post(path, content=raw, headers={"content-type": "application/json"})
        body = assert_problem(resp, 422, "validation-error", path)
        assert [e["field"] for e in body["errors"]] == ["full_name"]
    raw = '{"email": "a\\ud800b@example.com", "full_name": "Fine"}'
    resp = api.post(path, content=raw, headers={"content-type": "application/json"})
    assert_problem(resp, 422, "validation-error", path)
    assert api.get("/api/v1/health").status_code == 200  # and the server carries on


def test_unknown_route_is_problem_json(api):
    path = "/api/v1/no-such-thing"
    body = assert_problem(api.get(path), 404, "not-found", path)
    assert body["detail"] != "Task not found"  # the framework's own 404, not ours
    assert_problem(api.get("/nope"), 404, "not-found", "/nope")


def test_405_is_problem_json(api):
    path = "/api/v1/health"
    resp = api.delete(path)
    assert_problem(resp, 405, "method-not-allowed", path)
    assert "GET" in resp.headers["allow"]  # the framework's own headers survive


def test_500_hides_internals(api):
    path = "/api/v1/demo/boom"
    resp = api.get(path)
    body = assert_problem(resp, 500, "internal-error", path)
    for leaked in ("secret detail", "RuntimeError", "Traceback", ".py"):
        assert leaked not in resp.text, leaked
    assert set(body) == MEMBERS
    # The server may close the connection after an unexpected error, so ask on a fresh one.
    assert httpx.get(f"{api.base_url}/api/v1/health", trust_env=False).status_code == 200


def test_duplicate_email_is_409_problem(api):
    first = create_user(api)
    path = "/api/v1/users"
    resp = api.post(path, json={"email": first["email"].upper(), "full_name": "Someone Else"})
    body = assert_problem(resp, 409, "conflict", path)
    assert body["detail"] == "Email already registered"
    assert first["email"] not in resp.text  # the address is not echoed


def test_integrity_error_never_returns_500(api):
    owner = create_user(api)
    task_path = "/api/v1/tasks"
    task = api.post(task_path, json={"title": "Mine", "owner_id": owner["id"]}).json()
    put_path = f"{task_path}/{task['id']}"
    duplicate = api.post("/api/v1/users", json={"email": owner["email"], "full_name": "Dup"})
    orphan = api.post(task_path, json={"title": "Orphan", "owner_id": UNKNOWN})
    moved = api.put(put_path, json={"title": "Moved", "owner_id": UNKNOWN})
    assert_problem(duplicate, 409, "conflict", "/api/v1/users")
    for resp, path in ((orphan, task_path), (moved, put_path)):
        body = assert_problem(resp, 422, "validation-error", path)
        assert [e["field"] for e in body["errors"]] == ["owner_id"]
    assert api.get(put_path).json() == task  # the failed PUT changed nothing


def test_unauthorized_forbidden_rate_limited_and_fallbacks():
    result = run_in_lab(LAB, ["uv", "run", "python", "-c", UNIT_SCRIPT], with_services=False)
    assert result.returncode == 0, result.stdout + result.stderr
    out = json.loads(result.stdout.strip().splitlines()[-1])
    for path, status, slug in (("/unauthorized", 401, "unauthorized"), ("/forbidden", 403, "forbidden")):
        body = out[path]["body"]
        assert out[path]["status"] == status
        assert out[path]["headers"]["content-type"].startswith("application/problem+json")
        assert (body["type"], body["title"], body["status"], body["instance"]) == (
            TYPE_BASE + slug, HTTPStatus(status).phrase, status, path)
    limited = out["/rate-limited"]
    assert limited["status"] == 429
    assert limited["headers"]["retry-after"] == "7"
    assert limited["body"]["type"] == TYPE_BASE + "rate-limited"
    assert limited["body"]["title"] == "Too Many Requests"
    assert out["/unique"]["status"] == 409  # a unique violation nobody handled by hand
    assert out["/unique"]["body"]["type"] == TYPE_BASE + "conflict"
    other = out["/other-constraint"]  # any other database error: a generic 500, nothing leaked
    assert other["status"] == 500
    assert other["body"]["type"] == TYPE_BASE + "internal-error"
    assert "secret detail" not in json.dumps(other["body"])
    assert any("secret detail" in line and "IntegrityError" in line for line in out["logged"])


def test_no_ad_hoc_errors_left_in_app():
    app = lab_dir(LAB) / "app"
    for source in app.rglob("*.py"):
        if source == app / "core" / "errors.py":
            continue  # the one place that builds error responses (and names the framework's exception)
        text = source.read_text(encoding="utf-8")
        assert "HTTPException" not in text, source
        assert "JSONResponse" not in text, source
