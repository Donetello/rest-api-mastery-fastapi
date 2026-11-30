"""Redis and observability settings: the URL follows REDIS_PORT unless it is set."""

import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("REDIS_URL", "REDIS_PORT", "CACHE_ENABLED", "CACHE_TTL_SECONDS", "LOG_FORMAT"):
        monkeypatch.delenv(name, raising=False)


def settings() -> Settings:
    return Settings(_env_file=None)  # type: ignore[call-arg]


def test_the_defaults():
    result = settings()

    assert result.redis_url == "redis://127.0.0.1:6379/0"
    assert (result.cache_enabled, result.cache_ttl_seconds, result.log_format) == (True, 60, "json")


def test_the_url_follows_redis_port(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("REDIS_PORT", "16379")

    assert settings().redis_url == "redis://127.0.0.1:16379/0"


def test_an_explicit_url_wins(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("REDIS_PORT", "16379")
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")

    assert settings().redis_url == "redis://redis:6379/0"


@pytest.mark.parametrize("name, value", [("LOG_FORMAT", "xml"), ("CACHE_TTL_SECONDS", "0")])
def test_bad_values_are_refused(monkeypatch: pytest.MonkeyPatch, name: str, value: str):
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        settings()
