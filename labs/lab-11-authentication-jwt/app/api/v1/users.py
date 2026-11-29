from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.api.v1.deps import CurrentUser, TaskRepositoryDep, UserRepositoryDep, get_current_user
from app.core.errors import NotFoundError
from app.models.task import Task
from app.models.user import User
from app.schemas.task import TaskRead
from app.schemas.user import UserRead

router = APIRouter(prefix="/users", tags=["Users"])

UserId = Annotated[int, Path(ge=1, le=2_147_483_647)]  # the largest value of the integer column


@router.get("/me", response_model=UserRead)
async def read_current_user(user: CurrentUser) -> User:
    return user


# Temporary and deliberately unscoped: any signed-in user can read anyone's tasks.
# Lesson 12 scopes tasks to their owner.
@router.get(
    "/{user_id}/tasks", response_model=list[TaskRead], dependencies=[Depends(get_current_user)]
)
async def list_user_tasks(
    user_id: UserId, users: UserRepositoryDep, tasks: TaskRepositoryDep
) -> list[Task]:
    if await users.get(user_id) is None:
        raise NotFoundError("User not found")
    return await tasks.list(owner_id=user_id)
