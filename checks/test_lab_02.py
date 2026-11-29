"""Lab 2: the standard-library notes API that shows what travels over HTTP."""

import socket

import httpx

LAB = 2


def create_note(api: httpx.Client, text: str = "buy milk") -> dict:
    """Create a note through the API so each test sets up the data it needs."""
    resp = api.post("/notes", json={"text": text})
    assert resp.status_code == 201
    return resp.json()


def raw_request(api: httpx.Client, request: bytes) -> bytes:
    """Send hand-written bytes to the server (httpx refuses to send some invalid requests)."""
    with socket.create_connection((api.base_url.host, api.base_url.port), timeout=10) as sock:
        sock.sendall(request)
        reply = b""
        while chunk := sock.recv(4096):
            reply += chunk
    return reply


def test_post_returns_201_location_and_body(api):
    resp = api.post("/notes", json={"text": "hello"})
    assert resp.status_code == 201
    created = resp.json()
    assert created["text"] == "hello"
    assert resp.headers["location"] == f"/notes/{created['id']}"
    assert api.get(resp.headers["location"]).json() == created


def test_accept_text_plain_returns_text(api):
    note = create_note(api, "plain words")
    resp = api.get(f"/notes/{note['id']}", headers={"Accept": "text/plain"})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain")
    assert "plain words" in resp.text
    listing = api.get("/notes", headers={"Accept": "text/plain"})
    assert listing.headers["content-type"].startswith("text/plain")
    assert f"{note['id']}: plain words" in listing.text


def test_unsupported_accept_returns_406(api):
    create_note(api)
    assert api.get("/notes", headers={"Accept": "image/png"}).status_code == 406


def test_wrong_method_returns_405_with_allow_header(api):
    resp = api.patch("/notes", json={"text": "x"})
    assert resp.status_code == 405
    allowed = {method.strip() for method in resp.headers["allow"].split(",")}
    assert {"GET", "POST"} <= allowed
    assert "PATCH" not in allowed


def test_etag_and_conditional_get_returns_304(api):
    note = create_note(api)
    first = api.get(f"/notes/{note['id']}")
    etag = first.headers["etag"]
    assert etag
    again = api.get(f"/notes/{note['id']}", headers={"If-None-Match": etag})
    assert again.status_code == 304
    assert again.content == b""
    other = api.get(f"/notes/{note['id']}", headers={"If-None-Match": '"something-else"'})
    assert other.status_code == 200


def test_malformed_json_returns_400(api):
    headers = {"Content-Type": "application/json"}
    assert api.post("/notes", content=b"{not json", headers=headers).status_code == 400
    assert api.post("/notes", content=b'{"text": "ok"', headers=headers).status_code == 400
    assert api.post("/notes", json={"title": "no text field"}).status_code == 400
    assert api.post("/notes", json=["not", "an", "object"]).status_code == 400


def test_body_that_is_not_utf8_returns_400(api):
    resp = api.post("/notes", content=b'{"text": "\xff\xfe"}', headers={"Content-Type": "application/json"})
    assert resp.status_code == 400


def test_non_numeric_content_length_returns_400(api):
    reply = raw_request(
        api,
        b"POST /notes HTTP/1.1\r\nHost: test\r\nContent-Length: abc\r\nConnection: close\r\n\r\n",
    )
    assert reply.startswith(b"HTTP/1.1 400")


def test_head_returns_headers_without_body(api):
    note = create_note(api)
    path = f"/notes/{note['id']}"
    got = api.get(path)
    head = api.head(path)
    assert head.status_code == 200
    assert head.content == b""
    assert head.headers["content-type"] == got.headers["content-type"]
    assert head.headers["content-length"] == got.headers["content-length"] != "0"
    assert head.headers["etag"] == got.headers["etag"]
