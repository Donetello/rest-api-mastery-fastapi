from typing import Any

from fastapi import APIRouter

router = APIRouter(prefix="/tasks", tags=["Tasks"])

TASKS: dict[int, dict[str, Any]] = {
    1: {
        "id": 1,
        "title": "Write the lab README",
        "description": "Explain how to start the app.",
        "status": "todo",
        "priority": "high",
        "due_date": "2026-12-01",
        "created_at": "2026-11-29T09:00:00Z",
        "updated_at": "2026-11-29T09:00:00Z",
    },
    2: {
        "id": 2,
        "title": "Record the lesson",
        "description": None,
        "status": "in_progress",
        "priority": "medium",
        "due_date": None,
        "created_at": "2026-11-29T09:30:00Z",
        "updated_at": "2026-11-29T10:15:00Z",
    },
}


@router.get("")
def list_tasks() -> list[dict[str, Any]]:
    return list(TASKS.values())
