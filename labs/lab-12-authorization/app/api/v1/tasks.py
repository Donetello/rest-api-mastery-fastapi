from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response

from app.api.v1.deps import TaskRepositoryDep
from app.core.errors import NotFoundError
from app.models.task import Task
from app.schemas.task import TaskCreate, TaskRead, TaskReplace, TaskStatus, TaskUpdate

# TaskRepositoryDep needs the signed-in user, so every route here needs a token and sees only
# that user's tasks.
router = APIRouter(prefix="/tasks", tags=["Tasks"])

TaskId = Annotated[int, Path(ge=1, le=2_147_483_647)]  # the largest value of the integer column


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
    task = await repository.create(body)
    response.headers["Location"] = f"/api/v1/tasks/{task.id}"
    return task


@router.get("/{task_id}", response_model=TaskRead)
async def get_task(task: TaskDep) -> Task:
    return task


@router.put("/{task_id}", response_model=TaskRead)
async def replace_task(task: TaskDep, repository: TaskRepositoryDep, body: TaskReplace) -> Task:
    return await repository.replace(task, body)


@router.patch("/{task_id}", response_model=TaskRead)
async def update_task(task: TaskDep, repository: TaskRepositoryDep, body: TaskUpdate) -> Task:
    return await repository.update(task, body)


@router.delete("/{task_id}", status_code=204)
async def delete_task(task: TaskDep, repository: TaskRepositoryDep) -> None:
    await repository.delete(task)
