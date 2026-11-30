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

from app.api.v1.deps import get_cache, get_notifier, get_redis
from app.config import get_settings
from app.core.rate_limit import InMemoryStore
from app.core.security import create_access_token
from app.db.session import commit_then_run_hooks, get_session
from app.main import app
from app.models.user import User
from app.services.email import get_email_sender
from tests.database import prepare_database
from tests.factories import make_user
from tests.fakes import FakeEmailSender, FakeNotifier, FakeRedis, FakeTaskCache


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


@pytest.fixture
def fake_notifier() -> FakeNotifier:
    return FakeNotifier()


@pytest.fixture
def fake_cache() -> FakeTaskCache:
    return FakeTaskCache()


@pytest.fixture
def fake_redis() -> FakeRedis:
    return FakeRedis()


@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """One test's session. Everything it does, commits included, is undone when the test ends."""
    async with engine.connect() as connection:
        outer = await connection.begin()  # the transaction nobody commits
        session = AsyncSession(
            bind=connection,
            join_transaction_mode="create_savepoint",  # a commit releases a savepoint only
            expire_on_commit=False,
        )
        yield session
        await session.close()
        await outer.rollback()


@pytest.fixture
async def app_under_test(
    session: AsyncSession,
    email_sender: FakeEmailSender,
    fake_notifier: FakeNotifier,
    fake_cache: FakeTaskCache,
    fake_redis: FakeRedis,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> AsyncIterator[FastAPI]:
    """The real app, wired to this test's session, a fake mailer, notifier, cache and Redis."""

    async def get_test_session() -> AsyncIterator[AsyncSession]:
        try:  # the same rule as the real get_session, on the test's session
            yield session
            await commit_then_run_hooks(session)
        except Exception:
            session.info.pop("after_commit", None)  # a failed request forgets its hooks
            await session.rollback()
            raise

    @asynccontextmanager
    async def test_session_factory() -> AsyncIterator[AsyncSession]:
        yield session  # the background export uses the test's session too, and never closes it

    app.dependency_overrides[get_session] = get_test_session
    app.dependency_overrides[get_email_sender] = lambda: email_sender
    app.dependency_overrides[get_notifier] = lambda: fake_notifier  # never the network
    app.dependency_overrides[get_cache] = lambda: fake_cache  # never Redis
    app.dependency_overrides[get_redis] = lambda: fake_redis
    app.state.rate_limit_store = InMemoryStore()
    monkeypatch.setattr("app.services.exports.SessionFactory", test_session_factory)
    monkeypatch.setattr(get_settings(), "exports_dir", str(tmp_path / "exports"))
    monkeypatch.setattr(get_settings(), "outbox_dir", str(tmp_path / "outbox"))
    yield app
    app.dependency_overrides.clear()


def client_for(app: FastAPI, user: User | None = None) -> httpx.AsyncClient:
    """An HTTP client that calls the app in-process; signed in as `user` if one is given."""
    headers = {}
    if user is not None:
        headers["Authorization"] = f"Bearer {create_access_token(user.id, user.role)}"
    return httpx.AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers=headers
    )


@pytest.fixture
async def client(app_under_test: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with client_for(app_under_test) as client:
        yield client


@pytest.fixture
async def auth_client(app_under_test: FastAPI, user: User) -> AsyncIterator[httpx.AsyncClient]:
    async with client_for(app_under_test, user) as client:
        yield client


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
