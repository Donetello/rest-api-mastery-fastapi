from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task
from app.schemas.task import TaskCreate, TaskReplace, TaskStatus, TaskUpdate


def track_completion(task: Task) -> None:
    """completed_at belongs to the server: set when a task becomes done, cleared when it leaves."""
    if task.status == TaskStatus.DONE and task.completed_at is None:
        task.completed_at = datetime.now(UTC)
    elif task.status != TaskStatus.DONE:
        task.completed_at = None


class TaskRepository:
    """All the SQL for tasks. It never commits: get_session does, once per request."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list(
        self, status: TaskStatus | None = None, owner_id: int | None = None
    ) -> list[Task]:
        statement = select(Task).order_by(Task.id)
        if status is not None:
            statement = statement.where(Task.status == status)
        if owner_id is not None:
            statement = statement.where(Task.owner_id == owner_id)
        result = await self.session.scalars(statement)
        return [*result]

    async def get(self, task_id: int) -> Task | None:
        return await self.session.get(Task, task_id)

    async def create(self, data: TaskCreate) -> Task:
        task = Task(**data.model_dump())
        track_completion(task)
        self.session.add(task)
        await self.session.flush()  # sends the INSERT now, so the id and timestamps exist
        return task

    async def replace(self, task: Task, data: TaskReplace) -> Task:
        for field, value in data.model_dump().items():  # every field: omitted ones are defaults
            setattr(task, field, value)
        return await self.save(task)

    async def update(self, task: Task, data: TaskUpdate) -> Task:
        for field, value in data.model_dump(exclude_unset=True).items():  # only what was sent
            setattr(task, field, value)
        return await self.save(task)

    async def save(self, task: Task) -> Task:
        track_completion(task)
        await self.session.flush()  # sends the UPDATE; the database sets updated_at
        await self.session.refresh(task)  # read updated_at back: after an UPDATE it is stale
        return task

    async def delete(self, task: Task) -> None:
        await self.session.delete(task)
        await self.session.flush()
