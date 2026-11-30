from fastapi import APIRouter

from app.config import get_settings

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    summary="Is the process up? (liveness)",
    response_description="The process is running.",
)
def health() -> dict[str, str]:
    settings = get_settings()
    return {"status": "ok", "app": settings.app_name, "environment": settings.environment}
