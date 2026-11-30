"""The request id and the access log, on the real app and on a small one that breaks on purpose."""

import logging
import re

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport

from app.core.errors import register_error_handlers
from app.core.logging import JsonFormatter
from app.core.middleware import AccessLogMiddleware, RequestIdMiddleware
from app.models.user import User

GENERATED = re.compile(r"[0-9a-f]{32}")


async def test_an_incoming_request_id_is_echoed(client: httpx.AsyncClient):
    response = await client.get("/api/v1/health", headers={"X-Request-ID": "trace-me-42"})

    assert response.headers["x-request-id"] == "trace-me-42"


async def test_a_missing_request_id_is_generated_and_differs_per_request(client: httpx.AsyncClient):
    one, two = await client.get("/api/v1/health"), await client.get("/api/v1/health")

    assert GENERATED.fullmatch(one.headers["x-request-id"])
    assert one.headers["x-request-id"] != two.headers["x-request-id"]


@pytest.mark.parametrize("hostile", ["has spaces", "x" * 65, "semi;colon", ""])
async def test_an_unsafe_request_id_is_replaced(client: httpx.AsyncClient, hostile: str):
    response = await client.get("/api/v1/health", headers={"X-Request-ID": hostile})

    assert GENERATED.fullmatch(response.headers["x-request-id"])


async def test_error_responses_carry_the_id_too(client: httpx.AsyncClient):
    for response in (await client.get("/api/v1/nothing-here"), await client.get("/api/v1/tasks")):
        assert response.status_code in (401, 404)
        assert GENERATED.fullmatch(response.headers["x-request-id"])


def broken_app() -> FastAPI:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret internal detail")

    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(RequestIdMiddleware)
    return app


async def test_an_unhandled_error_is_a_500_problem_with_the_id_and_the_logs_name_it(
    caplog: pytest.LogCaptureFixture,
):
    caplog.set_level(logging.INFO)
    transport = ASGITransport(app=broken_app(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/boom", headers={"X-Request-ID": "boom-1"})

    assert response.status_code == 500 and "secret internal detail" not in response.text
    assert response.headers["x-request-id"] == "boom-1"  # the handler runs outside the middleware
    assert response.headers["content-type"].startswith("application/problem+json")
    lines = [(r.name, r.levelname, getattr(r, "status", None)) for r in caplog.records]
    assert ("app.errors", "ERROR", None) in lines and ("app.access", "INFO", 500) in lines
    assert all(json_line(r)["request_id"] == "boom-1" for r in caplog.records if r.name != "httpx")


def json_line(record: logging.LogRecord) -> dict:
    import json

    return json.loads(JsonFormatter().format(record))


async def test_the_access_log_line_has_what_a_reader_needs_and_nothing_else(
    auth_client: httpx.AsyncClient, user: User, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.INFO, logger="app.access")

    await auth_client.get(
        "/api/v1/tasks?limit=5&password=SECRET-IN-THE-QUERY"
    )  # a 422: not a filter

    (entry,) = [r for r in caplog.records if r.name == "app.access"]
    assert (entry.method, entry.path, entry.status) == ("GET", "/api/v1/tasks", 422)
    assert entry.duration_ms >= 0
    assert "SECRET" not in entry.getMessage() and "SECRET" not in str(entry.__dict__)


async def test_the_user_is_logged_once_it_is_known(
    auth_client: httpx.AsyncClient, user: User, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.INFO, logger="app.access")

    await auth_client.get("/api/v1/tasks")

    (entry,) = [r for r in caplog.records if r.name == "app.access"]
    assert json_line(entry)["user_id"] == user.id


async def test_probes_are_logged_at_debug_so_they_do_not_flood_the_log(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.INFO, logger="app.access")

    for path in ("/api/v1/health", "/api/v1/health/ready", "/metrics"):
        await client.get(path)
    assert [r for r in caplog.records if r.name == "app.access"] == []

    await client.get("/api/v1/nothing-here")
    assert [r.status for r in caplog.records if r.name == "app.access"] == [404]
