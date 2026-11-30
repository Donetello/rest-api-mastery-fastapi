"""GET /metrics: Prometheus text, with the route template as a label and a bounded set of labels."""

import re

import httpx

from tests.factories import make_task


def series(text: str, name: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith(name + "{")]


async def count(client: httpx.AsyncClient, method: str, route: str, status: int) -> float:
    """The counter now. The app lives as long as the test run, so tests compare before and after."""
    wanted = f'http_requests_total{{method="{method}",route="{route}",status="{status}"}} '
    for line in (await client.get("/metrics")).text.splitlines():
        if line.startswith(wanted):
            return float(line.removeprefix(wanted))
    return 0.0


async def test_the_label_is_the_route_template_not_the_path(
    auth_client: httpx.AsyncClient, session, user
):
    route = "/api/v1/tasks/{task_id}"
    before = await count(auth_client, "GET", route, 200)
    first, second = await make_task(session, user), await make_task(session, user)
    for task in (first, second):
        await auth_client.get(f"/api/v1/tasks/{task.id}")

    text = (await auth_client.get("/metrics")).text

    assert await count(auth_client, "GET", route, 200) == before + 2  # two ids, one series
    assert series(text, "http_request_duration_seconds_bucket")
    assert series(text, "http_request_duration_seconds_sum")
    assert f"/api/v1/tasks/{first.id}" not in text and f"/api/v1/tasks/{second.id}" not in text


async def test_an_unknown_path_gets_one_fixed_label(client: httpx.AsyncClient):
    before = await count(client, "GET", "unmatched", 404)
    for path in ("/nothing/1", "/nothing/2", "/wp-login.php"):
        assert (await client.get(path)).status_code == 404

    text = (await client.get("/metrics")).text

    assert await count(client, "GET", "unmatched", 404) == before + 3  # three paths, one series
    assert "wp-login" not in text and "/nothing/" not in text


async def test_status_and_method_are_labels(client: httpx.AsyncClient):
    before = (
        await count(client, "GET", "/api/v1/tasks", 401),
        await count(client, "DELETE", "/api/v1/health", 405),
    )
    await client.get("/api/v1/tasks")  # 401: no token
    await client.delete("/api/v1/health")  # 405: the route exists, the method does not

    after = (
        await count(client, "GET", "/api/v1/tasks", 401),
        await count(client, "DELETE", "/api/v1/health", 405),
    )
    assert after == (before[0] + 1, before[1] + 1)


async def test_the_endpoint_is_prometheus_text_and_not_part_of_the_api(client: httpx.AsyncClient):
    response = await client.get("/metrics")

    assert response.status_code == 200 and response.headers["content-type"].startswith("text/plain")
    assert re.search(r"^# TYPE http_request_duration_seconds histogram$", response.text, re.M)
    assert "/metrics" not in (await client.get("/openapi.json")).json()["paths"]
    assert (await client.get("/api/v1/metrics")).status_code == 404
    scrapes = series((await client.get("/metrics")).text, "http_requests_total")
    assert not any('route="/metrics"' in s for s in scrapes)  # scraping is not traffic
