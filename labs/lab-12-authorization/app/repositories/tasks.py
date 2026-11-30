from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models.task import Task
from app.schemas.task import TaskCreate, TaskReplace, TaskStatus, TaskUpdate


def track_completion(task: Task) -> None:
    """completed_at belongs to the server: set when a task becomes done, cleared when it leaves."""
    if task.status == TaskStatus.DONE and task.completed_at is None:
        task.completed_at = datetime.now(UTC)
    elif task.status != TaskStatus.DONE:
        task.completed_at = None


class TaskRepository:
    """All the SQL for tasks, for one owner. It never commits: get_session does, once per request.

    Every query carries the owner's id, and a write to someone else's task is refused, so another
    user's task is simply not there.
    """

    def __init__(self, session: AsyncSession, owner_id: int) -> None:
        self.session = session
        self.owner_id = owner_id

    async def list(self, status: TaskStatus | None = None) -> list[Task]:
        statement = select(Task).where(Task.owner_id == self.owner_id).order_by(Task.id)
        if status is not None:
            statement = statement.where(Task.status == status)
        result = await self.session.scalars(statement)
        return [*result]

    async def get(self, task_id: int) -> Task | None:
        statement = select(Task).where(Task.id == task_id, Task.owner_id == self.owner_id)
        return await self.session.scalar(statement)

    async def create(self, data: TaskCreate) -> Task:
        task = Task(**data.model_dump(), owner_id=self.owner_id)  # the caller, never the body
        track_completion(task)
        self.session.add(task)
        await self.session.flush()  # sends the INSERT now, so the id and timestamps exist
        return task

    def refuse_foreign(self, task: Task) -> None:
        """A task that was not loaded for this owner is never written: it does not exist for us."""
        if task.owner_id != self.owner_id:
            raise NotFoundError("Task not found")

    async def replace(self, task: Task, data: TaskReplace) -> Task:
        self.refuse_foreign(task)  # before the first change, so nothing is left half-edited
        for field, value in data.model_dump().items():  # every field: omitted ones are defaults
            setattr(task, field, value)
        return await self.save(task)

    async def update(self, task: Task, data: TaskUpdate) -> Task:
        self.refuse_foreign(task)
        for field, value in data.model_dump(exclude_unset=True).items():  # only what was sent
            setattr(task, field, value)
        return await self.save(task)

    async def save(self, task: Task) -> Task:
        self.refuse_foreign(task)
        track_completion(task)
        await self.session.flush()  # sends the UPDATE; the database sets updated_at
        await self.session.refresh(task)  # read updated_at back: after an UPDATE it is stale
        return task

    async def delete(self, task: Task) -> None:
        await self.session.execute(
            delete(Task).where(Task.id == task.id, Task.owner_id == self.owner_id)
        )
