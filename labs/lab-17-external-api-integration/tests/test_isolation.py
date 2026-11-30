"""Two tests that need the same row: both pass only if each test's data is rolled back."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from tests.factories import make_user


async def test_first_test_creates_the_user(session: AsyncSession):
    await make_user(session, email="same@example.com")

    assert await session.scalar(select(func.count()).select_from(User)) == 1


async def test_second_test_creates_the_same_user(session: AsyncSession):
    await make_user(session, email="same@example.com")  # a unique email: fails if data is left over

    assert await session.scalar(select(func.count()).select_from(User)) == 1
