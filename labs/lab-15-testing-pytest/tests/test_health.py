import httpx


async def test_health_reports_the_test_configuration(client: httpx.AsyncClient):
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "app": "Task API (tests)", "environment": "test"}


async def test_unknown_route_is_a_problem_document(client: httpx.AsyncClient):
    response = await client.get("/api/v1/nothing-here")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
