from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response

from app.api.v1.deps import TaskRepositoryDep
from app.config import get_settings
from app.core.errors import NotFoundError
from app.core.rate_limit import rate_limit
from app.models.task import Task
from app.schemas.common import TaskPage, TaskQuery
from app.schemas.task import TaskCreate, TaskRead, TaskReplace, TaskUpdate

settings = get_settings()
api_limit = rate_limit("api", settings.rate_limit_api, settings.rate_limit_window_seconds, "user")
# TaskRepositoryDep needs the signed-in user, so every route here needs a token and sees only
# that user's tasks.
router = APIRouter(
    prefix="/tasks",
    tags=["Tasks"],
    dependencies=[Depends(api_limit)],
)

TaskId = Annotated[int, Path(ge=1, le=2_147_483_647)]  # the largest value of the integer column


async def get_task_or_404(task_id: TaskId, repository: TaskRepositoryDep) -> Task:
    task = await repository.get(task_id)
    if task is None:
        raise NotFoundError("Task not found")
    return task


TaskDep = Annotated[Task, Depends(get_task_or_404)]


@router.get(
    "",
    response_model=TaskPage,
    response_description="One page of the caller's tasks.",
)
async def list_tasks(
    repository: TaskRepositoryDep, query: Annotated[TaskQuery, Query()]
) -> TaskPage:
    tasks, total = await repository.list(query)
    return TaskPage(items=tasks, total=total, limit=query.limit, offset=query.offset)


@router.post(
    "",
    status_code=201,
    response_model=TaskRead,
    response_description="The task was created.",
)
async def create_task(response: Response, repository: TaskRepositoryDep, body: TaskCreate) -> Task:
    task = await repository.create(body)
    response.headers["Location"] = f"/api/v1/tasks/{task.id}"
    return task


@router.get(
    "/{task_id}",
    response_model=TaskRead,
    response_description="The task.",
)
async def get_task(task: TaskDep) -> Task:
    return task


@router.put(
    "/{task_id}",
    response_model=TaskRead,
    response_description="The task after replacement.",
)
async def replace_task(task: TaskDep, repository: TaskRepositoryDep, body: TaskReplace) -> Task:
    return await repository.replace(task, body)


@router.patch(
    "/{task_id}",
    response_model=TaskRead,
    response_description="The task after the change.",
)
async def update_task(task: TaskDep, repository: TaskRepositoryDep, body: TaskUpdate) -> Task:
    return await repository.update(task, body)


@router.delete(
    "/{task_id}",
    status_code=204,
    response_description="The task is gone. No body.",
)
async def delete_task(task: TaskDep, repository: TaskRepositoryDep) -> None:
    await repository.delete(task)
