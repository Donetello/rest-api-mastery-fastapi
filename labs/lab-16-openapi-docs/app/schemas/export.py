from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, computed_field


class ExportStatus(StrEnum):
    PENDING = "pending"  # the row exists, the background function has not started
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class ExportRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": 7,
                    "status": "done",
                    "created_at": "2026-11-29T10:00:00Z",
                    "download_url": "/api/v1/tasks/exports/7/download",
                }
            ]
        },
    )

    id: int
    status: ExportStatus
    created_at: datetime

    @computed_field
    @property
    def download_url(self) -> str | None:
        """The file's address, once there is a file."""
        if self.status != ExportStatus.DONE:
            return None
        return f"/api/v1/tasks/exports/{self.id}/download"
