from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Request, Response
from pydantic import BaseModel

from app.api.v1.deps import (
    CacheDep,
    CurrentUser,
    InvalidatesTasks,
    NotifierDep,
    TaskRepositoryDep,
)
from app.config import get_settings
from app.core.cache import TaskCache
from app.core.errors import NotFoundError, problem_responses
from app.core.openapi import cache_header, location_header
from app.core.rate_limit import rate_limit
from app.models.task import Task
from app.models.user import User
from app.schemas.common import TaskPage, TaskQuery
from app.schemas.task import TaskCreate, TaskRead, TaskReplace, TaskStatus, TaskUpdate
from app.services.notifications import NotificationClient

settings = get_settings()
api_limit = rate_limit("api", settings.rate_limit_api, settings.rate_limit_window_seconds, "user")
# TaskRepositoryDep needs the signed-in user, so every route here needs a token and sees only
# that user's tasks.
router = APIRouter(
    prefix="/tasks",
    tags=["Tasks"],
    dependencies=[Depends(api_limit)],
    responses=problem_responses(401, 429),  # what every route here can answer
)

TaskId = Annotated[int, Path(ge=1, le=2_147_483_647)]  # the largest value of the integer column


async def get_task_or_404(task_id: TaskId, repository: TaskRepositoryDep) -> Task:
    task = await repository.get(task_id)
    if task is None:
        raise NotFoundError("Task not found")
    return task


TaskDep = Annotated[Task, Depends(get_task_or_404)]


async def cached_json(
    request: Request,
    response: Response,
    user: User,
    cache: TaskCache,
    load: Callable[[], Awaitable[BaseModel]],
) -> Response:
    """The user's cached answer to this request, or the loaded one, cached for the next time."""
    key = await cache.key_for(user.id, request.url.path, request.url.query)
    body = await cache.get(key)
    state = "hit" if body is not None else "miss"
    if body is None:
        body = (await load()).model_dump_json()  # an error raised here is never cached
        await cache.set(key, body)
    headers = {**response.headers, "X-Cache": state}  # the rate-limit headers set by the dependency
    return Response(body, media_type="application/json", headers=headers)


def notify_when_done(
    background: BackgroundTasks,
    notifier: NotificationClient,
    user: User,
    task: Task,
    was_done: bool,
) -> None:
    """After the response: tell the notification service, once, when a task becomes done."""
    if task.status == TaskStatus.DONE and not was_done:
        background.add_task(notifier.task_completed, user.email, task.title)  # plain strings only


@router.get(
    "",
    response_model=TaskPage,
    summary="List my tasks, one page at a time",
    response_description="One page of the caller's tasks.",
    responses={200: cache_header(), **problem_responses(422)},
)
async def list_tasks(
    request: Request,
    response: Response,
    user: CurrentUser,
    cache: CacheDep,
    repository: TaskRepositoryDep,
    query: Annotated[TaskQuery, Query()],
) -> Response:
    async def load() -> TaskPage:
        tasks, total = await repository.list(query)
        return TaskPage(items=tasks, total=total, limit=query.limit, offset=query.offset)

    return await cached_json(request, response, user, cache, load)


@router.post(
    "",
    status_code=201,
    response_model=TaskRead,
    dependencies=[InvalidatesTasks],
    summary="Create a task owned by the caller",
    response_description="The task was created.",
    responses={
        201: location_header("URL of the new task, for example /api/v1/tasks/42."),
        **problem_responses(422),
    },
)
async def create_task(
    response: Response,
    repository: TaskRepositoryDep,
    body: TaskCreate,
    background: BackgroundTasks,
    notifier: NotifierDep,
    user: CurrentUser,
) -> Task:
    task = await repository.create(body)
    notify_when_done(background, notifier, user, task, was_done=False)
    response.headers["Location"] = f"/api/v1/tasks/{task.id}"
    return task


@router.get(
    "/{task_id}",
    response_model=TaskRead,
    summary="Read one of my tasks",
    response_description="The task.",
    responses={200: cache_header(), **problem_responses(404, 422)},
)
async def get_task(
    task_id: TaskId,
    request: Request,
    response: Response,
    user: CurrentUser,
    cache: CacheDep,
    repository: TaskRepositoryDep,
) -> Response:
    async def load() -> TaskRead:
        task = await repository.get(task_id)
        if task is None:
            raise NotFoundError("Task not found")
        return TaskRead.model_validate(task)

    return await cached_json(request, response, user, cache, load)


@router.put(
    "/{task_id}",
    response_model=TaskRead,
    dependencies=[InvalidatesTasks],
    summary="Replace a task (send every field)",
    response_description="The task after replacement.",
    responses=problem_responses(404, 422),
)
async def replace_task(
    task: TaskDep,
    repository: TaskRepositoryDep,
    body: TaskReplace,
    background: BackgroundTasks,
    notifier: NotifierDep,
    user: CurrentUser,
) -> Task:
    was_done = task.status == TaskStatus.DONE
    task = await repository.replace(task, body)
    notify_when_done(background, notifier, user, task, was_done)
    return task


@router.patch(
    "/{task_id}",
    response_model=TaskRead,
    dependencies=[InvalidatesTasks],
    summary="Change some fields of a task",
    response_description="The task after the change.",
    responses=problem_responses(404, 422),
)
async def update_task(
    task: TaskDep,
    repository: TaskRepositoryDep,
    body: TaskUpdate,
    background: BackgroundTasks,
    notifier: NotifierDep,
    user: CurrentUser,
) -> Task:
    was_done = task.status == TaskStatus.DONE
    task = await repository.update(task, body)
    notify_when_done(background, notifier, user, task, was_done)
    return task


@router.delete(
    "/{task_id}",
    status_code=204,
    dependencies=[InvalidatesTasks],
    summary="Delete a task",
    response_description="The task is gone. No body.",
    responses=problem_responses(404, 422),
)
async def delete_task(task: TaskDep, repository: TaskRepositoryDep) -> None:
    await repository.delete(task)
