"""Fill the database with demo users and tasks: python -m app.seed

Safe to run again: a user is matched by email and a task by owner and title, so nothing is
created twice.
"""

import asyncio
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionFactory, engine
from app.models.task import Task
from app.models.user import User

SEED_PASSWORD = "Password123!"  # every demo account; fake, for local development only
USERS = {
    "alice@example.com": "Alice Archer",
    "bob@example.com": "Bob Baker",
    "admin@example.com": "Ada Admin",
}

ADMINS = {"admin@example.com"}  # the only way to make an admin: no API does it, on purpose

# (owner, title, status, priority, days until due; negative = overdue, None = no due date)
TASKS = [
    ("alice@example.com", "Write the project brief", "done", "high", -7),
    ("alice@example.com", "Review the API contract", "done", "medium", -3),
    ("alice@example.com", "Set up the staging database", "in_progress", "high", 2),
    ("alice@example.com", "Draft the release notes", "todo", "low", 14),
    ("alice@example.com", "Plan the next sprint", "todo", "medium", None),
    ("bob@example.com", "Fix the login redirect", "in_progress", "high", 1),
    ("bob@example.com", "Add pagination to the list page", "todo", "medium", 10),
    ("bob@example.com", "Update the onboarding guide", "todo", "low", None),
    ("bob@example.com", "Rotate the staging passwords", "done", "high", -1),
    ("bob@example.com", "Triage the open bug reports", "in_progress", "medium", -2),
    ("admin@example.com", "Audit user accounts", "todo", "high", 5),
    ("admin@example.com", "Archive last quarter's tasks", "done", "low", -14),
]


async def seed() -> None:
    today = date.today()
    async with SessionFactory() as session:
        users: dict[str, User] = {}
        for email, full_name in USERS.items():
            user = await session.scalar(select(User).where(User.email == email))
            if user is None:
                hashed_password = hash_password(SEED_PASSWORD)
                user = User(email=email, full_name=full_name, hashed_password=hashed_password)
                session.add(user)
            if email in ADMINS:  # only promotes: any other user keeps the role it has
                user.role = "admin"
            users[email] = user
        await session.flush()  # the new users get their ids here

        for owner, title, status, priority, days in TASKS:
            existing = await session.scalar(
                select(Task).where(Task.owner_id == users[owner].id, Task.title == title)
            )
            if existing is None:
                session.add(
                    Task(
                        owner_id=users[owner].id,
                        title=title,
                        status=status,
                        priority=priority,
                        due_date=None if days is None else today + timedelta(days=days),
                        completed_at=datetime.now(UTC) if status == "done" else None,
                    )
                )
        await session.commit()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
