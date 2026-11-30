"""Every error is an RFC 9457 problem document, whichever part of the app raised it."""

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport
from sqlalchemy.exc import IntegrityError

from app.core.errors import register_error_handlers

PROBLEM_KEYS = {"type", "title", "status", "detail", "instance"}


async def test_not_found_has_the_problem_shape(auth_client: httpx.AsyncClient):
    response = await auth_client.get("/api/v1/tasks/424242")

    body = response.json()
    assert response.headers["content-type"].startswith("application/problem+json")
    assert set(body) == PROBLEM_KEYS
    assert body["type"] == "https://taskapi.example/problems/not-found"
    assert (body["title"], body["status"]) == ("Not Found", 404)
    assert body["instance"] == "/api/v1/tasks/424242"


async def test_validation_problem_lists_each_bad_field_and_never_echoes_input(
    auth_client: httpx.AsyncClient,
):
    secret = "not-a-valid-status-" + "x" * 5

    response = await auth_client.post("/api/v1/tasks", json={"title": "", "status": secret})

    body = response.json()
    assert response.status_code == 422
    assert set(body) == PROBLEM_KEYS | {"errors"}
    assert {error["field"] for error in body["errors"]} == {"title", "status"}
    assert all(set(error) == {"field", "message"} for error in body["errors"])
    assert secret not in response.text


async def test_malformed_json_is_a_422_problem(auth_client: httpx.AsyncClient):
    response = await auth_client.post(
        "/api/v1/tasks", content=b"{not json", headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "body"


async def test_framework_errors_are_problems_too(client: httpx.AsyncClient):
    unknown = await client.get("/no/such/route")
    wrong_method = await client.delete("/api/v1/health")

    assert unknown.status_code == 404
    assert unknown.json()["type"].endswith("/not-found")
    assert wrong_method.status_code == 405
    assert wrong_method.json()["type"].endswith("/method-not-allowed")
    assert wrong_method.headers["content-type"].startswith("application/problem+json")


async def test_unauthorized_problem_names_the_scheme(client: httpx.AsyncClient):
    response = await client.get("/api/v1/tasks")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["type"].endswith("/unauthorized")


def small_app(error: Exception) -> FastAPI:
    """A tiny app whose one route raises `error`, to reach handlers no real route can trigger."""
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/boom")
    async def boom() -> None:
        raise error

    return app


async def get_boom(error: Exception) -> httpx.Response:
    # raise_app_exceptions=False: let the app answer 500 like a server would, not re-raise to us.
    transport = ASGITransport(app=small_app(error), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/boom")


async def test_an_unexpected_error_is_a_500_that_leaks_nothing(caplog: pytest.LogCaptureFixture):
    response = await get_boom(RuntimeError("secret detail: password=hunter2"))

    assert response.status_code == 500
    assert response.json()["detail"] == "Something went wrong on our side."
    assert "hunter2" not in response.text
    assert "secret detail" in caplog.text  # the server's log has it; the client does not


class UniqueViolation(Exception):
    sqlstate = "23505"


async def test_an_unhandled_unique_violation_is_a_409():
    response = await get_boom(IntegrityError("INSERT ...", {}, UniqueViolation()))

    assert response.status_code == 409
    assert response.json()["detail"] == "That value is already in use."


async def test_any_other_integrity_error_is_a_500(caplog: pytest.LogCaptureFixture):
    response = await get_boom(IntegrityError("INSERT ...", {}, Exception("null value")))

    assert response.status_code == 500
