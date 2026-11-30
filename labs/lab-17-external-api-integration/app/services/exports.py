"""Building the CSV export of one user's tasks. run_export runs after the response was sent."""

import asyncio
import logging
from pathlib import Path

from app.config import get_settings
from app.db.session import SessionFactory
from app.repositories.exports import ExportRepository
from app.repositories.tasks import TaskRepository
from app.schemas.export import ExportStatus
from app.services.export_csv import write_csv

logger = logging.getLogger("app.exports")


def export_path(export_id: int) -> Path:
    """The file's name comes from the export's id, never from anything the client sent."""
    return Path(get_settings().exports_dir) / f"export-{export_id}.csv"


async def set_status(export_id: int, owner_id: int, status: ExportStatus) -> None:
    """Its own session, committed at once: a poll sees the new status while the work goes on."""
    async with SessionFactory() as session:
        await ExportRepository(session, owner_id).set_status(export_id, status)
        await session.commit()


async def build_export(export_id: int, owner_id: int) -> None:
    await set_status(export_id, owner_id, ExportStatus.RUNNING)
    await asyncio.sleep(get_settings().export_delay_seconds)  # stands in for slow work
    async with SessionFactory() as session:  # never the request's session: it is closed by now
        tasks = await TaskRepository(session, owner_id).list_all()
    await asyncio.to_thread(write_csv, export_path(export_id), tasks)
    await set_status(export_id, owner_id, ExportStatus.DONE)


async def run_export(export_id: int, owner_id: int) -> None:
    """Never raises: nobody is waiting for this function, so the status carries the outcome."""
    try:
        await build_export(export_id, owner_id)
    except Exception:
        logger.exception("Export %s failed", export_id)
        try:
            await set_status(export_id, owner_id, ExportStatus.FAILED)
        except Exception:
            logger.exception("Export %s could not be marked failed", export_id)
