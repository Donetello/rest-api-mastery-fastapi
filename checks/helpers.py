"""Small assertions shared by the per-lab checks."""

import httpx


def problem(resp: httpx.Response) -> dict:
    """Assert the response is an RFC 9457 problem document and return its JSON body."""
    content_type = resp.headers.get("content-type", "")
    assert content_type.startswith("application/problem+json"), content_type
    return resp.json()


def register(
    api: httpx.Client, email: str, password: str = "Password123!", full_name: str = "Test User"
) -> dict:
    """Create an account through POST /auth/register (lab 11 on) and return the new user."""
    body = {"email": email, "password": password, "full_name": full_name}
    resp = api.post("/api/v1/auth/register", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def auth_headers(api: httpx.Client, email: str, password: str = "Password123!") -> dict[str, str]:
    """Log in through the OAuth2 password form and return the Authorization header to send."""
    resp = api.post("/api/v1/auth/login", data={"username": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}
