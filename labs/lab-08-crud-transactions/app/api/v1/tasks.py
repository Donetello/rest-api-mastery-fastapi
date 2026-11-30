from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, Response

from app.api.v1.deps import TaskRepositoryDep
from app.config import Settings, get_settings
from app.models.task import Task
from app.schemas.task import TaskCreate, TaskRead, TaskReplace, TaskStatus, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["Tasks"])

TaskId = Annotated[int, Path(ge=1, le=2_147_483_647)]  # the largest value of the integer column


async def get_task_or_404(task_id: TaskId, repository: TaskRepositoryDep) -> Task:
    task = await repository.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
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


# Registered before "/{task_id}" so that "bulk" is never read as a task id.
@router.post("/bulk", status_code=201, response_model=list[TaskRead], include_in_schema=False)
async def create_tasks_bulk(
    repository: TaskRepositoryDep,
    settings: Annotated[Settings, Depends(get_settings)],
    bodies: Annotated[list[TaskCreate], Body(max_length=100)],
    fail_after: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> list[Task]:
    created: list[Task] = []
    for body in bodies:
        created.append(await repository.create(body))
        if settings.environment == "local" and fail_after == len(created):
            raise RuntimeError(f"demo failure after {fail_after} rows")  # a 500, on purpose
    return created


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
