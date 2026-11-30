import httpx


async def test_health_says_only_that_the_process_is_up(client: httpx.AsyncClient):
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}  # nothing about the setup


async def test_unknown_route_is_a_problem_document(client: httpx.AsyncClient):
    response = await client.get("/api/v1/nothing-here")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
