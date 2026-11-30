from fastapi import APIRouter

from app.schemas.common import HealthStatus

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthStatus,
    summary="Is the process up? (liveness)",
    response_description="The process is running.",
)
def health() -> HealthStatus:
    return HealthStatus(status="ok")
