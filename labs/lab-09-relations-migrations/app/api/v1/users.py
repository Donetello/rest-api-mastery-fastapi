from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from sqlalchemy.exc import IntegrityError

from app.api.v1.deps import TaskRepositoryDep, UserRepositoryDep
from app.models.task import Task
from app.models.user import User
from app.schemas.task import TaskRead
from app.schemas.user import UserCreate, UserRead

# Temporary and deliberately insecure: anyone can create users and read anyone's tasks.
# Lessons 11 and 12 replace this with registration, login and permissions.
router = APIRouter(prefix="/users", tags=["Users"])

UserId = Annotated[int, Path(ge=1, le=2_147_483_647)]  # the largest value of the integer column


@router.post("", status_code=201, response_model=UserRead)
async def create_user(repository: UserRepositoryDep, body: UserCreate) -> User:
    try:
        return await repository.create(body)
    except IntegrityError:  # the only constraint a new user can break is the unique email
        raise HTTPException(status_code=409, detail="Email already registered") from None


@router.get("/{user_id}/tasks", response_model=list[TaskRead])
async def list_user_tasks(
    user_id: UserId, users: UserRepositoryDep, tasks: TaskRepositoryDep
) -> list[Task]:
    if await users.get(user_id) is None:
        raise HTTPException(status_code=404, detail="User not found")
    return await tasks.list(owner_id=user_id)
