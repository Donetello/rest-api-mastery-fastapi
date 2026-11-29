"""Small assertions shared by the per-lab checks."""

import httpx


def problem(resp: httpx.Response) -> dict:
    """Assert the response is an RFC 9457 problem document and return its JSON body."""
    content_type = resp.headers.get("content-type", "")
    assert content_type.startswith("application/problem+json"), content_type
    return resp.json()
