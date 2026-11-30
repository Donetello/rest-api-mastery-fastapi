from datetime import UTC, date, datetime

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from tests.factories import make_task

TASKS = "/api/v1/tasks"
SAME_MOMENT = datetime(2030, 1, 1, 12, 0, tzinfo=UTC)


def day(number: int) -> datetime:
    return datetime(2030, 1, number, 12, 0, tzinfo=UTC)


async def titles(client: httpx.AsyncClient, **params: object) -> list[str]:
    response = await client.get(TASKS, params=params)
    assert response.status_code == 200
    return [item["title"] for item in response.json()["items"]]


@pytest.fixture
async def twenty_five_tasks(session: AsyncSession, user: User) -> None:
    for number in range(1, 26):
        await make_task(session, user, title=f"Task {number:02d}")


@pytest.mark.usefixtures("twenty_five_tasks")
async def test_default_page_is_the_first_twenty_with_the_total(auth_client: httpx.AsyncClient):
    page = (await auth_client.get(TASKS)).json()

    assert (page["limit"], page["offset"], page["total"]) == (20, 0, 25)
    assert len(page["items"]) == 20


@pytest.mark.usefixtures("twenty_five_tasks")
async def test_pages_follow_each_other_without_gaps_or_overlap(auth_client: httpx.AsyncClient):
    first = await titles(auth_client, limit=10, offset=0, sort="title")
    second = await titles(auth_client, limit=10, offset=10, sort="title")
    third = await titles(auth_client, limit=10, offset=20, sort="title")

    assert (len(first), len(second), len(third)) == (10, 10, 5)
    assert first + second + third == [f"Task {number:02d}" for number in range(1, 26)]


@pytest.mark.usefixtures("twenty_five_tasks")
async def test_an_offset_past_the_end_is_an_empty_page_not_an_error(
    auth_client: httpx.AsyncClient,
):
    page = (await auth_client.get(TASKS, params={"offset": 100})).json()

    assert page["items"] == [] and page["total"] == 25


async def test_filter_by_status_and_priority(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    await make_task(session, user, title="a", status="todo", priority="low")
    await make_task(session, user, title="b", status="todo", priority="high")
    await make_task(session, user, title="c", status="done", priority="high")

    assert await titles(auth_client, status="todo", sort="title") == ["a", "b"]
    assert await titles(auth_client, priority="high", sort="title") == ["b", "c"]
    assert await titles(auth_client, status="todo", priority="high") == ["b"]
    page = (await auth_client.get(TASKS, params={"status": "done"})).json()
    assert page["total"] == 1  # the total counts matches, not the whole table


async def test_due_date_filters_include_the_day_itself_and_skip_tasks_without_one(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    await make_task(session, user, title="early", due_date=date(2031, 1, 10))
    await make_task(session, user, title="middle", due_date=date(2031, 1, 20))
    await make_task(session, user, title="late", due_date=date(2031, 1, 30))
    await make_task(session, user, title="undated")

    before = await titles(auth_client, due_before="2031-01-20", sort="due_date")
    after = await titles(auth_client, due_after="2031-01-20", sort="due_date")
    window = await titles(
        auth_client, due_after="2031-01-10", due_before="2031-01-20", sort="due_date"
    )

    assert before == ["early", "middle"]
    assert after == ["middle", "late"]
    assert window == ["early", "middle"]


@pytest.fixture
async def mixed_tasks(session: AsyncSession, user: User) -> None:
    # Made in this order, one day apart: banana first, apple last.
    await make_task(session, user, title="banana", priority="medium", due_date=date(2031, 3, 1),
                    created_at=day(1))  # fmt: skip
    await make_task(session, user, title="cherry", priority="high", due_date=None,
                    created_at=day(2))  # fmt: skip
    await make_task(session, user, title="apple", priority="low", due_date=date(2031, 2, 1),
                    created_at=day(3))  # fmt: skip


@pytest.mark.usefixtures("mixed_tasks")
@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("title", ["apple", "banana", "cherry"]),
        ("-title", ["cherry", "banana", "apple"]),
        ("priority", ["apple", "banana", "cherry"]),  # low, medium, high: by meaning, not A to Z
        ("-priority", ["cherry", "banana", "apple"]),
        ("due_date", ["apple", "banana", "cherry"]),  # no due date goes last ...
        ("-due_date", ["banana", "apple", "cherry"]),  # ... in both directions
        ("created_at", ["banana", "cherry", "apple"]),  # oldest first
        ("-created_at", ["apple", "cherry", "banana"]),
    ],
)
async def test_sorting(auth_client: httpx.AsyncClient, sort: str, expected: list[str]):
    assert await titles(auth_client, sort=sort) == expected


async def test_equal_sort_values_are_ordered_by_id_so_pages_never_reshuffle(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    ids = [
        (
            await make_task(
                session, user, title=f"same {n}", created_at=SAME_MOMENT, priority="low"
            )
        ).id
        for n in range(7)
    ]

    ascending = (await auth_client.get(TASKS, params={"sort": "created_at"})).json()["items"]
    descending = (await auth_client.get(TASKS, params={"sort": "-priority"})).json()["items"]
    walked = []
    for offset in range(0, 7, 2):  # three-and-a-bit pages of two, all tied
        page = await auth_client.get(
            TASKS, params={"sort": "priority", "limit": 2, "offset": offset}
        )
        walked += [item["id"] for item in page.json()["items"]]

    assert [item["id"] for item in ascending] == ids
    assert [item["id"] for item in descending] == ids[::-1]
    assert walked == ids  # every task exactly once, in the same order, page after page


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"limit": "ten"},
        {"offset": -1},
        {"offset": 2147483648},
        {"sort": "owner_id"},
        {"sort": "title; DROP TABLE tasks"},
        {"status": "finished"},
        {"priority": "urgent"},
        {"due_before": "next week"},
        {"colour": "red"},
    ],
)
async def test_bad_query_parameters_are_422(auth_client: httpx.AsyncClient, params: dict):
    response = await auth_client.get(TASKS, params=params)

    assert response.status_code == 422
    assert response.json()["type"].endswith("/validation-error")
