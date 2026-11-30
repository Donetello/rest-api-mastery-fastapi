from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response

from app.api.v1.deps import TaskStore, get_next_task_id, get_task_store
from app.schemas.task import TaskCreate, TaskRead, TaskReplace, TaskStatus, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["Tasks"])


def utc_now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def find_task(task_id: int, store: TaskStore) -> dict[str, Any]:
    if task_id not in store:
        raise HTTPException(status_code=404, detail="Task not found")
    return store[task_id]


@router.get("", response_model=list[TaskRead])
def list_tasks(
    store: Annotated[TaskStore, Depends(get_task_store)],
    status: TaskStatus | None = None,
) -> list[dict[str, Any]]:
    tasks = list(store.values())
    if status is not None:
        tasks = [task for task in tasks if task["status"] == status]
    return tasks


@router.post("", status_code=201, response_model=TaskRead)
def create_task(
    response: Response,
    store: Annotated[TaskStore, Depends(get_task_store)],
    task_id: Annotated[int, Depends(get_next_task_id)],
    body: TaskCreate,
) -> dict[str, Any]:
    now = utc_now()
    task = {"id": task_id, **body.model_dump(), "created_at": now, "updated_at": now}
    store[task_id] = task
    response.headers["Location"] = f"/api/v1/tasks/{task_id}"
    return task


@router.get("/{task_id}", response_model=TaskRead)
def get_task(task_id: int, store: Annotated[TaskStore, Depends(get_task_store)]) -> dict[str, Any]:
    return find_task(task_id, store)


@router.put("/{task_id}", response_model=TaskRead)
def replace_task(
    task_id: int,
    body: TaskReplace,
    store: Annotated[TaskStore, Depends(get_task_store)],
) -> dict[str, Any]:
    task = find_task(task_id, store)
    task.update(body.model_dump(), updated_at=utc_now())
    return task


@router.patch("/{task_id}", response_model=TaskRead)
def update_task(
    task_id: int,
    body: TaskUpdate,
    store: Annotated[TaskStore, Depends(get_task_store)],
) -> dict[str, Any]:
    task = find_task(task_id, store)
    task.update(body.model_dump(exclude_unset=True), updated_at=utc_now())
    return task


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: int, store: Annotated[TaskStore, Depends(get_task_store)]) -> None:
    find_task(task_id, store)
    del store[task_id]
