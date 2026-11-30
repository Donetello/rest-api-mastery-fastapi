from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Response
from fastapi.responses import FileResponse

from app.api.v1.deps import CurrentUser, ExportRepositoryDep
from app.api.v1.tasks import api_limit  # the same limiter object: one counter per user for /tasks
from app.core.errors import ConflictError, NotFoundError, problem_responses
from app.core.openapi import location_header
from app.models.task_export import TaskExport
from app.schemas.export import ExportRead, ExportStatus
from app.services.exports import export_path, run_export

router = APIRouter(
    prefix="/tasks/exports",
    tags=["Exports"],
    dependencies=[Depends(api_limit)],
    responses=problem_responses(401, 429),
)

CSV_TEXT = {"type": "string"}  # the schema of a text/csv body
ExportId = Annotated[int, Path(ge=1, le=2_147_483_647)]  # the largest value of the integer column


async def get_export_or_404(export_id: ExportId, repository: ExportRepositoryDep) -> TaskExport:
    export = await repository.get(export_id)
    if export is None:  # someone else's export is just as missing
        raise NotFoundError("Export not found")
    return export


ExportDep = Annotated[TaskExport, Depends(get_export_or_404)]


@router.post(
    "",
    status_code=202,
    response_model=ExportRead,
    summary="Ask for a CSV export of my tasks (it is built in the background)",
    response_description="Accepted. Poll the export at the Location URL.",
    responses={202: location_header("URL of the export, for example /api/v1/tasks/exports/7.")},
)
async def create_export(
    response: Response,
    background: BackgroundTasks,
    repository: ExportRepositoryDep,
    user: CurrentUser,
) -> TaskExport:
    export = await repository.create()  # committed before the response, so before the task starts
    background.add_task(run_export, export.id, user.id)  # two numbers, not the request's session
    response.headers["Location"] = f"/api/v1/tasks/exports/{export.id}"
    return export


@router.get(
    "/{export_id}",
    response_model=ExportRead,
    summary="Check how an export is doing",
    response_description="The export and its status.",
    responses=problem_responses(404, 422),
)
async def get_export(export: ExportDep) -> TaskExport:
    return export


@router.get(
    "/{export_id}/download",
    response_class=FileResponse,
    summary="Download the finished CSV",
    responses={
        200: {"description": "The CSV file.", "content": {"text/csv": {"schema": CSV_TEXT}}},
        **problem_responses(404, 409, 422),
    },
)
async def download_export(export: ExportDep) -> FileResponse:
    if export.status == ExportStatus.FAILED:
        raise ConflictError("The export failed, so there is no file. Ask for a new export.")
    if export.status != ExportStatus.DONE:
        raise ConflictError(f"The export is not ready yet (status: {export.status}).")
    path = export_path(export.id)
    if not path.is_file():  # finished once, but the file has been removed since
        raise NotFoundError("The export file is no longer available")
    name = f"tasks-export-{export.id}.csv"
    return FileResponse(path, media_type="text/csv; charset=utf-8", filename=name)
