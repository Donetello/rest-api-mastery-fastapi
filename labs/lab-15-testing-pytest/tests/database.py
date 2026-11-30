"""Making the test database ready: create it if it is missing, then bring it up to date."""

import asyncio
import subprocess
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.environment import require_test_database

PROJECT_ROOT = Path(__file__).resolve().parent.parent


async def create_database_if_missing(url: str) -> None:
    """The init script in compose.yaml does this on a fresh volume; this covers an older volume."""
    require_test_database(url)
    target = make_url(url)
    # CREATE DATABASE cannot run inside a transaction, and the new database cannot be connected
    # to yet: so connect to the "postgres" maintenance database in autocommit mode.
    admin = create_async_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        async with admin.connect() as connection:
            query = text("SELECT 1 FROM pg_database WHERE datname = :name")
            exists = await connection.scalar(query, {"name": target.database})
            if not exists:
                await connection.execute(text(f'CREATE DATABASE "{target.database}"'))
    finally:
        await admin.dispose()


def run_migrations() -> None:
    """`alembic upgrade head` in a child process: Alembic starts its own event loop for this."""
    command = [sys.executable, "-m", "alembic", "upgrade", "head"]
    result = subprocess.run(command, cwd=PROJECT_ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"alembic upgrade head failed:\n{result.stdout}\n{result.stderr}")


async def prepare_database(url: str) -> None:
    await create_database_if_missing(url)
    await asyncio.to_thread(run_migrations)
