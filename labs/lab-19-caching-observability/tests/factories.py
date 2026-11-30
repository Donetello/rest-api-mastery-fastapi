"""Rows for tests that need data, written through the test's session.

Each factory commits, as the data would be committed before the request under test begins. In the
test session that only releases a savepoint, so the end of the test still rolls everything back.
A request that fails rolls back to that savepoint: it undoes its own work, never the setup.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.task import Task
from app.models.user import User

PASSWORD = "Password123!"
HASHED_PASSWORD = hash_password(PASSWORD)  # hashing is slow on purpose: do it once per run


async def make_user(session: AsyncSession, **overrides: object) -> User:
    fields = {
        "email": "user@example.com",
        "full_name": "Test User",
        "hashed_password": HASHED_PASSWORD,
        "role": "user",
    } | overrides
    user = User(**fields)
    session.add(user)
    await session.commit()
    return user


async def make_task(session: AsyncSession, owner: User, **overrides: object) -> Task:
    fields = {"title": "A task", "status": "todo", "priority": "medium", "owner_id": owner.id}
    task = Task(**(fields | overrides))
    session.add(task)
    await session.commit()
    return task
