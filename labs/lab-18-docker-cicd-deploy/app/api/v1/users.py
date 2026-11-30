from fastapi import APIRouter

from app.api.v1.deps import CurrentUser
from app.core.errors import problem_responses
from app.models.user import User
from app.schemas.user import UserRead

router = APIRouter(prefix="/users", tags=["Users"])


@router.get(
    "/me",
    response_model=UserRead,
    summary="Who am I?",
    response_description="The signed-in user.",
    responses=problem_responses(401),
)
async def get_current_user(user: CurrentUser) -> User:
    return user
