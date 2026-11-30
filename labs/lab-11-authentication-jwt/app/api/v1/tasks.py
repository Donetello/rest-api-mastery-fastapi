from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response
from sqlalchemy.exc import IntegrityError

from app.api.v1.deps import TaskRepositoryDep, get_current_user
from app.core.errors import NotFoundError, ValidationProblem
from app.models.task import Task
from app.schemas.task import TaskCreate, TaskRead, TaskReplace, TaskStatus, TaskUpdate

# Every task route needs a valid access token. Not yet scoped by owner: lesson 12 does that.
router = APIRouter(prefix="/tasks", tags=["Tasks"], dependencies=[Depends(get_current_user)])

TaskId = Annotated[int, Path(ge=1, le=2_147_483_647)]  # the largest value of the integer column


def unknown_owner() -> ValidationProblem:
    return ValidationProblem([{"field": "owner_id", "message": "does not match any user"}])


async def get_task_or_404(task_id: TaskId, repository: TaskRepositoryDep) -> Task:
    task = await repository.get(task_id)
    if task is None:
        raise NotFoundError("Task not found")
    return task


TaskDep = Annotated[Task, Depends(get_task_or_404)]


@router.get("", response_model=list[TaskRead])
async def list_tasks(repository: TaskRepositoryDep, status: TaskStatus | None = None) -> list[Task]:
    return await repository.list(status)


@router.post("", status_code=201, response_model=TaskRead)
async def create_task(response: Response, repository: TaskRepositoryDep, body: TaskCreate) -> Task:
    try:
        task = await repository.create(body)
    except IntegrityError:  # the only constraint a new task can break is its foreign key
        raise unknown_owner() from None
    response.headers["Location"] = f"/api/v1/tasks/{task.id}"
    return task


@router.get("/{task_id}", response_model=TaskRead)
async def get_task(task: TaskDep) -> Task:
    return task


@router.put("/{task_id}", response_model=TaskRead)
async def replace_task(task: TaskDep, repository: TaskRepositoryDep, body: TaskReplace) -> Task:
    try:
        return await repository.replace(task, body)
    except IntegrityError:
        raise unknown_owner() from None


@router.patch("/{task_id}", response_model=TaskRead)
async def update_task(task: TaskDep, repository: TaskRepositoryDep, body: TaskUpdate) -> Task:
    return await repository.update(task, body)


@router.delete("/{task_id}", status_code=204)
async def delete_task(task: TaskDep, repository: TaskRepositoryDep) -> None:
    await repository.delete(task)
