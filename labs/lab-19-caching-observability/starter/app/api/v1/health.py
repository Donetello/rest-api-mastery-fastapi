import asyncio
from collections.abc import Awaitable

from fastapi import APIRouter
from sqlalchemy import text

from app.api.v1.deps import RedisDep, SessionDep
from app.core.errors import ServiceUnavailableError, problem_responses
from app.schemas.common import HealthStatus

router = APIRouter(tags=["Health"])

CHECK_SECONDS = 1.0  # a dependency that has not answered by then counts as down


@router.get(
    "/health",
    response_model=HealthStatus,
    summary="Is the process up? (liveness)",
    response_description="The process is running.",
)
def health() -> HealthStatus:
    return HealthStatus(status="ok")


async def answers(check: Awaitable[object]) -> bool:
    """Did this dependency answer, within the time limit?"""
    try:
        await asyncio.wait_for(check, CHECK_SECONDS)
    except Exception:  # refused, reset, timed out: whatever it was, it did not answer
        return False
    return True
