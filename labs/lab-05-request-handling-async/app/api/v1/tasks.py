from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Response

from app.api.v1.deps import TaskStore, get_next_task_id, get_task_store

router = APIRouter(prefix="/tasks", tags=["Tasks"])


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def task_fields(body: dict[str, Any]) -> dict[str, Any]:
    """Pick the fields a client may set, with defaults for the ones left out."""
    if "title" not in body:
        raise HTTPException(status_code=422, detail="title is required")
    return {
        "title": body["title"],
        "description": body.get("description"),
        "status": body.get("status", "todo"),
        "priority": body.get("priority", "medium"),
        "due_date": body.get("due_date"),
    }


def find_task(task_id: int, store: TaskStore) -> dict[str, Any]:
    if task_id not in store:
        raise HTTPException(status_code=404, detail="Task not found")
    return store[task_id]


@router.get("")
def list_tasks(
    store: Annotated[TaskStore, Depends(get_task_store)],
    status: str | None = None,
) -> list[dict[str, Any]]:
    tasks = list(store.values())
    if status is not None:
        tasks = [task for task in tasks if task["status"] == status]
    return tasks


@router.post("", status_code=201)
def create_task(
    response: Response,
    store: Annotated[TaskStore, Depends(get_task_store)],
    task_id: Annotated[int, Depends(get_next_task_id)],
    body: Annotated[dict[str, Any], Body()],
    x_request_source: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    now = utc_now()
    task = {"id": task_id, **task_fields(body), "created_at": now, "updated_at": now}
    if x_request_source is not None:
        task["source"] = x_request_source
    store[task_id] = task
    response.headers["Location"] = f"/api/v1/tasks/{task_id}"
    return task


@router.get("/{task_id}")
def get_task(task_id: int, store: Annotated[TaskStore, Depends(get_task_store)]) -> dict[str, Any]:
    return find_task(task_id, store)


@router.put("/{task_id}")
def replace_task(
    task_id: int,
    body: Annotated[dict[str, Any], Body()],
    store: Annotated[TaskStore, Depends(get_task_store)],
) -> dict[str, Any]:
    task = find_task(task_id, store)
    task.update(task_fields(body), updated_at=utc_now())
    return task


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: int, store: Annotated[TaskStore, Depends(get_task_store)]) -> None:
    find_task(task_id, store)
    del store[task_id]
