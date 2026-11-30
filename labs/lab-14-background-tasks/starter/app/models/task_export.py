from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TaskExport(Base):
    """One request for a CSV export of the owner's tasks, and how far it has come."""

    __tablename__ = "task_exports"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20))  # pending, running, done or failed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
