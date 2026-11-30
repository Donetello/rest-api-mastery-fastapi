"""Create a task as a demo user, mark it done, and watch what the notification service sees.

Usage (from the lab folder, with the API and the notification service running):
    python -m scripts.finish_task              # watch for 3 seconds
    python -m scripts.finish_task 12           # watch for 12 seconds
It prints how long the PATCH took, then a line a second, with the seconds since the PATCH: how
many calls reached the notification service and how many it accepted. The API is at
http://127.0.0.1:$API_PORT (8000), the notification service at http://127.0.0.1:$NOTIFY_PORT (8100).
Every run signs in once, and the API allows 5 sign-ins a minute per address (RATE_LIMIT_LOGIN).
"""

import os
import sys
import time

import httpx

API = f"http://127.0.0.1:{os.environ.get('API_PORT', '8000')}/api/v1"
EMAIL = "finisher@example.com"  # registered on the first run; later runs get a 409 and sign in
PASSWORD = "Password123!"
NOTIFY = f"http://127.0.0.1:{os.environ.get('NOTIFY_PORT', '8100')}/_control"


def stand_in() -> str:
    try:
        state = httpx.get(NOTIFY, timeout=5).json()
    except httpx.TransportError:
        return "the notification service does not answer"
    return f"calls={state['calls']} received={state['received']}"


def main(argv: list[str]) -> int:
    seconds = int(argv[0]) if argv and argv[0].isdigit() else 3
    with httpx.Client(base_url=API, timeout=30) as api:
        user = {"email": EMAIL, "password": PASSWORD, "full_name": "Fin"}
        api.post("/auth/register", json=user)
        login = api.post("/auth/login", data={"username": EMAIL, "password": PASSWORD})
        api.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        task = api.post("/tasks", json={"title": "Write the report"}).json()
        started = time.perf_counter()
        response = api.patch(f"/tasks/{task['id']}", json={"status": "done"})
        print(f"PATCH answered {response.status_code} in {time.perf_counter() - started:.2f} s")
    while True:
        waited = time.perf_counter() - started
        print(f"after {waited:.1f} s: {stand_in()}")
        if waited >= seconds:
            return 0
        time.sleep(1)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
