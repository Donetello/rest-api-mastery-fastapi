"""The notification settings and the CORS switch."""

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.main import create_app

ALLOWED = "http://localhost:3000"
OTHER = "http://other.example"
PREFLIGHT = {
    "Access-Control-Request-Method": "GET",
    "Access-Control-Request-Headers": "authorization",
}


def settings() -> Settings:
    return Settings(_env_file=None)  # only the environment, never the developer's .env


def test_the_notification_url_defaults_to_the_documented_one(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("NOTIFY_PORT", raising=False)
    monkeypatch.delenv("NOTIFY_BASE_URL", raising=False)

    assert settings().notify_base_url == "http://localhost:8100"


def test_the_notification_url_follows_notify_port(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("NOTIFY_BASE_URL", raising=False)
    monkeypatch.setenv("NOTIFY_PORT", "18100")

    assert settings().notify_base_url == "http://localhost:18100"


def test_an_explicit_notification_url_wins_over_the_port(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("NOTIFY_PORT", "18100")
    monkeypatch.setenv("NOTIFY_BASE_URL", "http://notify.internal:9000")

    assert settings().notify_base_url == "http://notify.internal:9000"


def test_cors_origins_are_a_comma_separated_list(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert settings().cors_origins == []

    monkeypatch.setenv("CORS_ORIGINS", f" {ALLOWED}/ , http://localhost:5173 ,")

    assert settings().cors_origins == [ALLOWED, "http://localhost:5173"]


def test_a_wildcard_origin_is_refused(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000,*")

    with pytest.raises(ValidationError, match="wildcard"):
        settings()


async def preflight(
    monkeypatch: pytest.MonkeyPatch, origins: list[str], origin: str
) -> httpx.Response:
    monkeypatch.setattr(get_settings(), "cors_origins", origins)
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.options("/api/v1/tasks", headers={"Origin": origin, **PREFLIGHT})


async def test_a_configured_origin_gets_the_cors_headers(monkeypatch: pytest.MonkeyPatch):
    response = await preflight(monkeypatch, [ALLOWED], ALLOWED)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED


async def test_another_origin_gets_none(monkeypatch: pytest.MonkeyPatch):
    response = await preflight(monkeypatch, [ALLOWED], OTHER)

    assert "access-control-allow-origin" not in response.headers


async def test_without_configured_origins_there_is_no_cors_at_all(monkeypatch: pytest.MonkeyPatch):
    response = await preflight(monkeypatch, [], ALLOWED)

    assert "access-control-allow-origin" not in response.headers
    assert response.status_code == 405  # nobody answers a preflight: it is just an OPTIONS


async def test_the_lifespan_opens_and_closes_the_shared_client():
    app = create_app()

    async with app.router.lifespan_context(app):
        http = app.state.notifier.http
        assert str(http.base_url).rstrip("/") == get_settings().notify_base_url
        assert not http.is_closed

    assert http.is_closed


@pytest.mark.parametrize("scheme", ["postgres", "postgresql"])
def test_a_hosting_services_database_url_gets_the_async_driver(
    monkeypatch: pytest.MonkeyPatch, scheme: str
):
    monkeypatch.setenv("DATABASE_URL", f"{scheme}://user:secret@dpg-host:5432/appdb")

    assert settings().database_url == "postgresql+asyncpg://user:secret@dpg-host:5432/appdb"


def test_a_url_that_already_names_the_driver_is_left_alone(monkeypatch: pytest.MonkeyPatch):
    url = "postgresql+asyncpg://taskapi:taskapi@db:5432/taskapi"
    monkeypatch.setenv("DATABASE_URL", url)

    assert settings().database_url == url
