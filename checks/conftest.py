"""Shared fixtures: `api` is an HTTP client for the running lab named by the module's LAB constant."""

from collections.abc import Iterator

import httpx
import pytest

from harness import free_port_environment, running_lab


@pytest.fixture(scope="module")
def lab_env() -> dict[str, str]:
    """The host ports (API_PORT, DB_PORT, ...) the module's lab runs on, so a check can reach them."""
    return free_port_environment()


@pytest.fixture(scope="module")
def api(request, lab_env) -> Iterator[httpx.Client]:
    with running_lab(request.module.LAB, env=lab_env) as base_url:
        with httpx.Client(base_url=base_url, timeout=10, trust_env=False) as client:
            yield client
