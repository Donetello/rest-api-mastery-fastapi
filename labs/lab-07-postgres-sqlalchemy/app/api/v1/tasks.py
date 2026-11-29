from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.task import Task
from app.schemas.task import TaskCreate, TaskRead, TaskReplace, TaskStatus, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["Tasks"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
TaskId = Annotated[int, Path(ge=1, le=2_147_483_647)]  # the largest value of the integer column


def not_until_lab_8() -> HTTPException:
    return HTTPException(status_code=501, detail="Not implemented until lab 8")


@router.get("", response_model=list[TaskRead])
async def list_tasks(session: SessionDep, status: TaskStatus | None = None) -> list[Task]:
    statement = select(Task).order_by(Task.id)
    if status is not None:
        statement = statement.where(Task.status == status)
    result = await session.scalars(statement)
    return list(result)


@router.post("", status_code=201, response_model=TaskRead)
async def create_task(response: Response, session: SessionDep, body: TaskCreate) -> Task:
    task = Task(**body.model_dump())
    session.add(task)
    await session.commit()
    response.headers["Location"] = f"/api/v1/tasks/{task.id}"
    return task


@router.get("/{task_id}", response_model=TaskRead)
async def get_task(task_id: TaskId, session: SessionDep) -> Task:
    task = await session.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.put("/{task_id}", response_model=TaskRead)
async def replace_task(task_id: TaskId, body: TaskReplace) -> Task:
    raise not_until_lab_8()


@router.patch("/{task_id}", response_model=TaskRead)
async def update_task(task_id: TaskId, body: TaskUpdate) -> Task:
    raise not_until_lab_8()


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: TaskId) -> None:
    raise not_until_lab_8()
