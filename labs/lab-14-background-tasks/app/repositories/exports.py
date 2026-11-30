from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task_export import TaskExport
from app.schemas.export import ExportStatus


class ExportRepository:
    """All the SQL for exports, for one owner. It never commits: the caller does."""

    def __init__(self, session: AsyncSession, owner_id: int) -> None:
        self.session = session
        self.owner_id = owner_id

    async def create(self) -> TaskExport:
        export = TaskExport(owner_id=self.owner_id, status=ExportStatus.PENDING)
        self.session.add(export)
        await self.session.flush()  # sends the INSERT now, so the id and created_at exist
        return export

    async def get(self, export_id: int) -> TaskExport | None:
        statement = select(TaskExport).where(
            TaskExport.id == export_id, TaskExport.owner_id == self.owner_id
        )
        return await self.session.scalar(statement)

    async def set_status(self, export_id: int, status: ExportStatus) -> None:
        await self.session.execute(
            update(TaskExport)
            .where(TaskExport.id == export_id, TaskExport.owner_id == self.owner_id)
            .values(status=status)
        )
