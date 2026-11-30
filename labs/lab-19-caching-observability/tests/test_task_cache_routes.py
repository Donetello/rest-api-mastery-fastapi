"""The two cached reads and the four writes, and the cache. A dictionary stands in for Redis."""

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from tests.factories import make_task
from tests.fakes import FakeTaskCache

TASKS = "/api/v1/tasks"


async def test_the_second_list_request_is_a_hit_with_the_same_body(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    await make_task(session, user, title="Cache me")

    first = await auth_client.get(TASKS)
    second = await auth_client.get(TASKS)

    assert (first.headers["x-cache"], second.headers["x-cache"]) == ("miss", "hit")
    assert second.content == first.content and first.json()["items"][0]["title"] == "Cache me"
    assert second.headers["content-type"].startswith("application/json")
    assert "x-ratelimit-remaining" in second.headers  # the limiter's headers survive a hit


async def test_the_item_is_cached_too_and_each_item_has_its_own_entry(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    one = await make_task(session, user, title="One")
    two = await make_task(session, user, title="Two")

    first = await auth_client.get(f"{TASKS}/{one.id}")
    again = await auth_client.get(f"{TASKS}/{one.id}")
    other = await auth_client.get(f"{TASKS}/{two.id}")

    assert [r.headers["x-cache"] for r in (first, again, other)] == ["miss", "hit", "miss"]
    assert again.json()["id"] == one.id and other.json()["id"] == two.id


async def test_the_same_query_in_another_order_is_the_same_entry(
    auth_client: httpx.AsyncClient, fake_cache: FakeTaskCache
):
    first = await auth_client.get(f"{TASKS}?status=todo&limit=5")
    other_order = await auth_client.get(f"{TASKS}?limit=5&status=todo")
    other_query = await auth_client.get(f"{TASKS}?limit=6&status=todo")

    assert [r.headers["x-cache"] for r in (first, other_order, other_query)] == [
        "miss",
        "hit",
        "miss",
    ]


async def test_one_users_cached_page_is_never_served_to_another(
    auth_client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    session: AsyncSession,
    user: User,
):
    task = await make_task(session, user, title="Private to the first user")
    await auth_client.get(TASKS)
    await auth_client.get(f"{TASKS}/{task.id}")

    others_list = await other_client.get(TASKS)
    others_item = await other_client.get(f"{TASKS}/{task.id}")

    assert others_list.headers["x-cache"] == "miss" and others_list.json()["items"] == []
    assert others_item.status_code == 404 and "Private" not in others_item.text


async def test_every_write_forgets_the_users_cached_pages(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    task = await make_task(session, user, title="Before")
    item = f"{TASKS}/{task.id}"
    writes = [
        auth_client.post(TASKS, json={"title": "New"}),
        auth_client.put(item, json={"title": "Replaced"}),
        auth_client.patch(item, json={"title": "Patched"}),
    ]
    for write in writes:
        await auth_client.get(TASKS)
        await auth_client.get(item)
        assert (await auth_client.get(TASKS)).headers["x-cache"] == "hit"

        assert (await write).status_code in (200, 201)

        assert (await auth_client.get(TASKS)).headers["x-cache"] == "miss"
        assert (await auth_client.get(item)).headers["x-cache"] == "miss"

    assert (await auth_client.delete(item)).status_code == 204
    assert (await auth_client.get(item)).status_code == 404  # and not a stale 200 from the cache
    assert "Patched" not in (await auth_client.get(TASKS)).text


async def test_a_write_that_fails_forgets_nothing(
    auth_client: httpx.AsyncClient, other_client: httpx.AsyncClient, session: AsyncSession,
    user: User, other_user: User, fake_cache: FakeTaskCache,
):  # fmt: skip
    theirs = (await make_task(session, other_user)).id
    item = f"{TASKS}/{theirs}"

    assert (await other_client.patch(item, json={"title": ""})).status_code == 422
    assert (await auth_client.patch(item, json={"title": "Mine now"})).status_code == 404
    assert (await auth_client.post(TASKS, json={})).status_code == 422

    assert fake_cache.invalidated == []  # nothing was committed, so nothing is stale


async def test_a_write_forgets_only_after_it_is_committed(
    auth_client: httpx.AsyncClient, session: AsyncSession, fake_cache: FakeTaskCache,
    user: User, monkeypatch,
):  # fmt: skip
    events: list[str] = []
    commit = session.commit

    async def noting_commit() -> None:
        events.append("commit")
        await commit()

    async def noting_invalidate(user_id: int) -> None:
        events.append("forget")

    monkeypatch.setattr(session, "commit", noting_commit)
    monkeypatch.setattr(fake_cache, "invalidate_user", noting_invalidate)

    assert (await auth_client.post(TASKS, json={"title": "Order matters"})).status_code == 201

    assert events == ["commit", "forget"]


async def test_errors_are_never_cached(auth_client: httpx.AsyncClient, fake_cache: FakeTaskCache):
    missing = await auth_client.get(f"{TASKS}/123456")
    again = await auth_client.get(f"{TASKS}/123456")
    invalid = await auth_client.get(f"{TASKS}?limit=0")

    assert [r.status_code for r in (missing, again, invalid)] == [404, 404, 422]
    assert all("x-cache" not in r.headers for r in (missing, again, invalid))
    assert fake_cache.entries == {}


async def test_an_unauthenticated_request_never_reaches_the_cache(
    client: httpx.AsyncClient, fake_cache: FakeTaskCache
):
    response = await client.get(TASKS)

    assert response.status_code == 401 and "x-cache" not in response.headers
    assert fake_cache.entries == {} and fake_cache.versions == {}


async def test_a_disabled_cache_always_answers_from_the_database(
    auth_client: httpx.AsyncClient, app_under_test, session: AsyncSession, user: User
):
    from app.api.v1.deps import get_cache

    app_under_test.dependency_overrides[get_cache] = lambda: FakeTaskCache(enabled=False)
    await make_task(session, user)

    first, second = await auth_client.get(TASKS), await auth_client.get(TASKS)

    assert (first.headers["x-cache"], second.headers["x-cache"]) == ("miss", "miss")


async def test_only_the_two_reads_have_the_header(
    auth_client: httpx.AsyncClient, client: httpx.AsyncClient
):
    assert "x-cache" not in (await client.get("/api/v1/health")).headers
    assert "x-cache" not in (await auth_client.get("/api/v1/users/me")).headers
    assert "x-cache" not in (await auth_client.post(TASKS, json={"title": "Write"})).headers
