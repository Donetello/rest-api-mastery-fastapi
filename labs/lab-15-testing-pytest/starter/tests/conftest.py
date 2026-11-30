"""Fixtures for the whole suite, top to bottom: the database, a test's session, the app, clients."""

from tests.environment import TEST_DATABASE_URL, require_test_database  # first: sets the settings

# isort: split

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.config import get_settings
from app.core.rate_limit import InMemoryStore
from app.core.security import create_access_token
from app.db.session import get_session
from app.main import app
from app.models.user import User
from app.services.email import get_email_sender
from tests.database import prepare_database
from tests.factories import make_user
from tests.fakes import FakeEmailSender


@pytest.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    """The test database, migrated once per run. All tests share this engine and its event loop."""
    require_test_database(TEST_DATABASE_URL)
    await prepare_database(TEST_DATABASE_URL)
    engine = create_async_engine(TEST_DATABASE_URL)
    yield engine
    await engine.dispose()


@pytest.fixture
async def user(session: AsyncSession) -> User:
    return await make_user(session, email="user@example.com", full_name="Una User")


@pytest.fixture
async def other_user(session: AsyncSession) -> User:
    return await make_user(session, email="other@example.com", full_name="Otto Other")


@pytest.fixture
async def admin_user(session: AsyncSession) -> User:
    return await make_user(session, email="admin@example.com", full_name="Ada Admin", role="admin")


@pytest.fixture
def email_sender() -> FakeEmailSender:
    return FakeEmailSender()


def client_for(app: FastAPI, user: User | None = None) -> httpx.AsyncClient:
    """An HTTP client that calls the app in-process; signed in as `user` if one is given."""
    headers = {}
    if user is not None:
        headers["Authorization"] = f"Bearer {create_access_token(user.id, user.role)}"
    return httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers=headers
    )


@pytest.fixture
async def other_client(
    app_under_test: FastAPI, other_user: User
) -> AsyncIterator[httpx.AsyncClient]:
    async with client_for(app_under_test, other_user) as client:
        yield client


@pytest.fixture
async def admin_client(
    app_under_test: FastAPI, admin_user: User
) -> AsyncIterator[httpx.AsyncClient]:
    async with client_for(app_under_test, admin_user) as client:
        yield client
