"""The export lifecycle. With ASGITransport the background function has finished by the time
`post()` returns, so the response shows `pending` (it was made before the work began) and the very
next GET shows the outcome. No sleeping, no polling."""

import csv
import io
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.task_export import TaskExport
from app.models.user import User
from tests.factories import make_task

EXPORTS = "/api/v1/tasks/exports"
DONE_AT = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)
HEADER = [
    "id", "title", "description", "status", "priority",
    "due_date", "completed_at", "created_at", "updated_at",
]  # fmt: skip


def parse(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text, newline="")))


async def test_export_lifecycle_from_pending_to_download(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    first = await make_task(session, user, title="First", status="done", completed_at=DONE_AT)
    second = await make_task(session, user, title="Second", description="two, with a comma")

    started = await auth_client.post(EXPORTS)

    assert started.status_code == 202
    body = started.json()
    assert (body["status"], body["download_url"]) == ("pending", None)  # the answer came first
    assert started.headers["location"] == f"{EXPORTS}/{body['id']}"

    status = (await auth_client.get(started.headers["location"])).json()
    assert status["status"] == "done"
    assert status["download_url"] == f"{EXPORTS}/{body['id']}/download"

    download = await auth_client.get(status["download_url"])
    assert download.status_code == 200
    assert download.headers["content-type"] == "text/csv; charset=utf-8"
    assert f'filename="tasks-export-{body["id"]}.csv"' in download.headers["content-disposition"]
    rows = parse(download.text)
    assert rows[0] == HEADER
    assert [row[0] for row in rows[1:]] == [str(first.id), str(second.id)]  # oldest first
    assert rows[2][2] == "two, with a comma"  # the comma survived the round trip
    assert rows[1][6].startswith("2030-01-01") and rows[2][6] == ""  # only the done task


async def test_export_of_a_user_without_tasks_is_just_the_header(auth_client: httpx.AsyncClient):
    export = (await auth_client.post(EXPORTS)).json()

    download = await auth_client.get(f"{EXPORTS}/{export['id']}/download")

    assert parse(download.text) == [HEADER]


async def test_the_file_is_named_by_the_export_id_and_lives_in_the_exports_folder(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    await make_task(session, user, title="../../evil.csv")

    export = (await auth_client.post(EXPORTS)).json()

    folder = Path(get_settings().exports_dir)
    assert [path.name for path in folder.iterdir()] == [f"export-{export['id']}.csv"]


async def test_formulas_in_a_title_are_defused_in_the_csv(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    await make_task(session, user, title='=HYPERLINK("http://evil.example")')

    export = (await auth_client.post(EXPORTS)).json()
    rows = parse((await auth_client.get(f"{EXPORTS}/{export['id']}/download")).text)

    assert rows[1][1].startswith("'=HYPERLINK")


async def test_download_before_the_export_is_done_is_409(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    pending = TaskExport(owner_id=user.id, status="pending")  # as if the work had not started
    session.add(pending)
    await session.commit()

    response = await auth_client.get(f"{EXPORTS}/{pending.id}/download")

    assert response.status_code == 409
    assert "not ready" in response.json()["detail"]


async def test_a_failing_export_is_marked_failed_and_cannot_be_downloaded(
    auth_client: httpx.AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    blocker = tmp_path / "a-regular-file"
    blocker.write_text("not a folder", encoding="utf-8")
    monkeypatch.setattr(get_settings(), "exports_dir", str(blocker / "exports"))  # cannot be made

    started = await auth_client.post(EXPORTS)  # still 202: the failure happens afterwards
    status = (await auth_client.get(started.headers["location"])).json()
    download = await auth_client.get(f"{EXPORTS}/{status['id']}/download")

    assert started.status_code == 202
    assert (status["status"], status["download_url"]) == ("failed", None)
    assert download.status_code == 409
    assert "failed" in download.json()["detail"]
    assert str(tmp_path) not in download.text  # no server paths in an answer


async def test_a_done_export_whose_file_was_removed_is_404(auth_client: httpx.AsyncClient):
    export = (await auth_client.post(EXPORTS)).json()
    for file in Path(get_settings().exports_dir).iterdir():
        file.unlink()

    response = await auth_client.get(f"{EXPORTS}/{export['id']}/download")

    assert response.status_code == 404


async def test_unknown_export_is_404_and_bad_ids_are_422(auth_client: httpx.AsyncClient):
    assert (await auth_client.get(f"{EXPORTS}/2147483647")).status_code == 404
    for bad in ("0", "abc", "99999999999999999999"):
        assert (await auth_client.get(f"{EXPORTS}/{bad}")).status_code == 422


async def test_export_routes_need_a_token(client: httpx.AsyncClient):
    assert (await client.post(EXPORTS)).status_code == 401
    assert (await client.get(f"{EXPORTS}/1")).status_code == 401
    assert (await client.get(f"{EXPORTS}/1/download")).status_code == 401


async def test_exports_share_the_per_user_task_limit(auth_client: httpx.AsyncClient):
    for _ in range(30):
        assert (await auth_client.post(EXPORTS)).status_code == 202

    blocked = await auth_client.post(EXPORTS)

    assert blocked.status_code == 429
