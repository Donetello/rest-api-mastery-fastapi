from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings

engine = create_async_engine(get_settings().database_url)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def commit_then_run_hooks(session: AsyncSession) -> None:
    """Commit, and only then run what a route asked to happen after the commit (the cache)."""
    await session.commit()
    for hook in session.info.pop("after_commit", []):
        await hook()


async def get_session() -> AsyncIterator[AsyncSession]:
    """One unit of work per request: commit if the route finished, roll back if it raised."""
    async with SessionFactory() as session:
        try:
            yield session
            await commit_then_run_hooks(session)
        except Exception:
            await session.rollback()
            raise
