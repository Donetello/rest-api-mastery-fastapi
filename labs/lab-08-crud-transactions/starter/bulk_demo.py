"""Demo client for the hidden bulk route (it is not in /docs).

Usage: python bulk_demo.py [fail_after]
Posts three tasks to /api/v1/tasks/bulk, then counts the tasks the API lists.
"""

import json
import os
import sys
import urllib.error
import urllib.request

BASE_URL = f"http://127.0.0.1:{os.environ.get('API_PORT', '8000')}/api/v1"


def call(method: str, path: str, body: object = None) -> tuple[int, object]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE_URL + path, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read() or "null")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def main() -> None:
    query = f"?fail_after={sys.argv[1]}" if len(sys.argv) > 1 else ""
    tasks = [{"title": f"Bulk task {number}"} for number in (1, 2, 3)]
    status, _ = call("POST", "/tasks/bulk" + query, tasks)
    print(f"POST /tasks/bulk{query} -> {status}")
    _, listed = call("GET", "/tasks")
    print(f"tasks in the database: {len(listed)}")


if __name__ == "__main__":
    main()
