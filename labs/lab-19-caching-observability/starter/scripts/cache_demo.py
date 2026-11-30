"""Show what the cache does: sign in, read the list and its first task twice, one line a request.

Usage: python -m scripts.cache_demo [--user EMAIL] [--rename TITLE]

The API must be running; the port comes from API_PORT (default 8000). The user is one the seed made
(alice@example.com by default, password Password123!). With --rename the first task gets that title
before the reads: a write, which must make the next reads misses. The token is kept in
.demo-tokens.json, so signing in (which counts against the login limit) happens only when it must.
"""

import argparse
import json
import os
import sys
from pathlib import Path

import httpx

BASE_URL = f"http://127.0.0.1:{os.environ.get('API_PORT', '8000')}/api/v1"
SEED_PASSWORD = "Password123!"  # the demo accounts' fake password, from app/seed.py
TOKEN_FILE = Path(".demo-tokens.json")  # signed-in tokens, so a second run does not sign in again


def sign_in(client: httpx.Client, email: str) -> None:
    """Use the token saved by an earlier run if the API still accepts it; otherwise sign in."""
    tokens = json.loads(TOKEN_FILE.read_text()) if TOKEN_FILE.exists() else {}
    if email in tokens:
        client.headers["Authorization"] = f"Bearer {tokens[email]}"
        if client.get("/users/me").status_code == 200:
            return
    response = client.post("/auth/login", data={"username": email, "password": SEED_PASSWORD})
    if response.status_code != 200:
        sys.exit(f"sign-in answered {response.status_code}: {response.text[:200]}")
    tokens[email] = response.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {tokens[email]}"
    TOKEN_FILE.write_text(json.dumps(tokens))


def show(client: httpx.Client, label: str, path: str) -> dict:
    response = client.get(path)
    body = response.json()
    titles = [task["title"] for task in body["items"]] if "items" in body else [body.get("title")]
    cache = response.headers.get("x-cache", "-")
    remaining = response.headers.get("x-ratelimit-remaining", "-")
    line = f"{label:<6} {response.status_code}  X-Cache: {cache:<4}  remaining: {remaining:<4}"
    print(f"{line}  {titles}")
    return body


def main() -> None:
    parser = argparse.ArgumentParser(description="Read tasks twice and show X-Cache.")
    parser.add_argument("--user", default="alice@example.com")
    parser.add_argument("--rename", metavar="TITLE", help="change the first task's title first")
    options = parser.parse_args()
    with httpx.Client(base_url=BASE_URL, timeout=10, trust_env=False) as client:
        sign_in(client, options.user)
        listing = client.get("/tasks?limit=1&sort=title").json()  # another query: not the one shown
        first = listing["items"][0]["id"]
        if options.rename:
            done = client.patch(f"/tasks/{first}", json={"title": options.rename})
            print(f"PATCH task {first}: {done.status_code}")
        for label in ("list", "list", "task", "task"):
            show(
                client, label, "/tasks?limit=3&sort=title" if label == "list" else f"/tasks/{first}"
            )


if __name__ == "__main__":
    main()
