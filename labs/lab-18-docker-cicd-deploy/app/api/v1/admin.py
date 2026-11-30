from fastapi import APIRouter

from app.api.v1.deps import AdminUser, UserRepositoryDep
from app.core.errors import problem_responses
from app.models.user import User
from app.schemas.user import UserRead

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get(
    "/users",
    response_model=list[UserRead],
    summary="List every user (admins only)",
    response_description="All users.",
    responses=problem_responses(401, 403),
)
async def list_users(_: AdminUser, users: UserRepositoryDep) -> list[User]:
    return await users.list()
