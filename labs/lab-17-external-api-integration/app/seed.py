"""Fill the database with demo users and tasks: python -m app.seed

Safe to run again: a user is matched by email and a task by owner and title, so nothing is
created twice.

python -m app.seed --bulk 50000 adds one more user with that many tasks, for timing lists and
pages. Also safe to run again: it only adds the tasks that are missing.
"""

import argparse
import asyncio
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, insert, select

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


BULK_EMAIL = "bulk@example.com"
BULK_PREFIX = "Bulk task "  # the marker: the tasks of the bulk user all start with this
BULK_BATCH = 5000  # rows per INSERT statement
BULK_STATUSES = ["todo", "in_progress", "done"]
BULK_PRIORITIES = ["low", "medium", "high"]


async def seed_bulk(count: int) -> None:
    """Make sure the bulk user has `count` tasks, inserting the missing ones in batches."""
    now = datetime.now(UTC)
    async with SessionFactory() as session:
        user = await session.scalar(select(User).where(User.email == BULK_EMAIL))
        if user is None:
            hashed_password = hash_password(SEED_PASSWORD)
            user = User(email=BULK_EMAIL, full_name="Bulk Buyer", hashed_password=hashed_password)
            session.add(user)
            await session.flush()
        have = await session.scalar(
            select(func.count()).select_from(Task).where(
                Task.owner_id == user.id, Task.title.startswith(BULK_PREFIX)
            )
        )
        rows = [
            {
                "owner_id": user.id,
                "title": f"{BULK_PREFIX}{number:06d}",
                "status": BULK_STATUSES[number % 3],
                "priority": BULK_PRIORITIES[number % 7 % 3],
                "due_date": None if number % 5 == 0 else date.today() + timedelta(days=number % 90),
                "created_at": now - timedelta(seconds=count - number),  # later number, newer
            }
            for number in range(have + 1, count + 1)
        ]
        for start in range(0, len(rows), BULK_BATCH):
            await session.execute(insert(Task), rows[start : start + BULK_BATCH])
        await session.commit()
    await engine.dispose()
    print(f"{BULK_EMAIL} has {max(have or 0, count)} tasks ({len(rows)} added)")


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
    parser = argparse.ArgumentParser(description="Fill the database with demo data.")
    parser.add_argument("--bulk", type=int, metavar="N", help="give one extra user N tasks")
    arguments = parser.parse_args()
    asyncio.run(seed() if arguments.bulk is None else seed_bulk(arguments.bulk))
