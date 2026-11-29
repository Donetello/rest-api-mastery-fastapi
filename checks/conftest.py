"""Shared fixtures: `api` is an HTTP client for the running lab named by the module's LAB constant."""

from collections.abc import Iterator

import httpx
import pytest

from harness import running_lab


@pytest.fixture(scope="module")
def api(request) -> Iterator[httpx.Client]:
    with running_lab(request.module.LAB) as base_url:
        with httpx.Client(base_url=base_url, timeout=10, trust_env=False) as client:
            yield client
