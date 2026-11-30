# Lesson 17: external API integration and API management

## Outcome

The student can make their API call somebody else's API and survive it. A notification service (a stand-in, in its own container) is told when a task becomes `done`, from a background task after the commit; the client has explicit time limits (four httpx phases and a 2 s cap per attempt), at most three attempts with a 0.2 s and a 0.4 s pause, retries only timeouts, connection errors and `5xx` (never a `4xx`), and a fallback that logs and returns `False`. They have seen the stand-in fail twice, answer slowly and disappear without the `PATCH` ever failing or slowing down, mocked it with `respx` in tests, turned on CORS for exact origins only, and read a policy for URL versioning, breaking changes, `Deprecation` and `Sunset` headers and what an API gateway adds.

## Before recording

- Start folder: a copy of `labs/lab-16-openapi-docs` (suggested name `task-api`; copy the folder, leave out `.venv` and `starter`; `.env.example` to `.env`). The reference end state is `labs/lab-17-external-api-integration`; keep it open in a second window. Nothing public changes: routes, schemas and statuses are lab 16's, so `openapi.json` stays as it is.
- Ten starter files, from `labs/lab-17-external-api-integration/starter/`, copied in before you start recording. Say what they are when you copy them; none is typed, and none changes what the API does.
  - `notification_service/main.py` and `notification_service/Dockerfile`: the stand-in for somebody else's API, a tiny separate FastAPI app that keeps what it receives in memory. `POST /notifications` answers 202, `GET /notifications` lists them, `POST /_control` makes it fail the next N calls (503, or `fail_status`) or answer slowly, `{"reset": true}` clears it. Pinned base image, non-root user. Say it plainly: nothing in this lab calls the public internet.
  - `compose.yaml`: lab 16's file plus the service `notify`, built from that folder, published on `127.0.0.1:${NOTIFY_PORT:-8100}` only, with a healthcheck.
  - `scripts/notify_control.py` and `scripts/finish_task.py`: two small helpers. `notify_control` sets `fail_next=2`, `fail_status=400`, `delay_ms=10000`, `reset` or `show` on the stand-in. `finish_task` creates a task as a demo user, marks it done, prints how long the `PATCH` took and then what the stand-in has seen, with the seconds since the `PATCH`.
  - `docs/api-versioning.md`: the policy document of step 13; you read it, you do not type it.
  - `tests/fakes.py`: lab 16's fakes plus `FakeNotifier`, a list that records notifications.
  - `tests/unit/test_notification_client.py`: eleven tests of the client against a respx mock (retry then success, give up after three, a 4xx is not retried, timeouts, the 2 s cap, no message in the log), without the one you type. `tests/test_task_notifications.py`: when a notification is and is not sent, and a dead service does not fail the request. `tests/unit/test_settings_and_cors.py`: the URL derived from `NOTIFY_PORT`, the origin list, preflight, the lifespan. These three import code you type later: run only the tests a step names.
- Typed by hand: 154 lines on camera, 5 of them in "Break it on purpose"; `python tools/typed_lines.py 17` counts the 149 of the walkthrough. Per step: settings 17 (step 2), dependencies 2 (step 3), the first test 8 (step 4), the client 20 + 20 (steps 5 and 6), lifespan and dependency 12 (step 7), the test seam 12 (step 8), create route 24 (step 9), replace and patch 24 (step 10), CORS 10 (step 11), nothing in steps 1, 12 and 13.
- Docker Desktop must be running; the images `postgres:18` and `python:3.13.3-slim-bookworm` pulled (the first `docker compose up` builds the stand-in). Port 5432 must be free (or `DB_PORT=5433` in `.env`), and 8100 (or `NOTIFY_PORT` in `.env`). Port 8000 must be free: the API runs with `uv run uvicorn app.main:app --reload --no-proxy-headers` in the first terminal for the whole walkthrough; everything else runs in the second terminal.
- Reset: delete the folder you recorded in and make a fresh copy of lab 16 with the starter files in place, and `docker compose down -v`. Nothing else is stored.
- On screen: editor with the folder tree open, two terminals (server, commands), the stand-in's own docs at `http://127.0.0.1:8100/docs`. The server's log is where the retries show: keep it visible.
- The `finish_task` script signs in once per run and the API allows five sign-ins a minute per address: if it prints a `429`, wait a minute.
- Rehearse the lab once on Windows (PowerShell) with Docker running, including both Break it items, then run the finished lab's check: `uv run --project checks pytest checks/test_lab_17.py -v` from the repository root (about two minutes: it starts the stand-in, stops it, makes it fail, slow and reject, checks CORS with and without a configured origin, and runs this lab's suite).
- If the take runs long: skip the settings test run in step 2, the `uv tree` check in step 3, the `27 passed` run in step 8 and the document headers in step 13 (state the result); in step 12 make the stand-in fail once and be slow once, not every variant. Drop the Break it item "Retry a 400" and show it from a pre-recorded run; keep "No time limit".

## Opening

- "The moment you call someone else's API, their outage is your outage, unless you design for it."
- Until now our API only talked to its own database, which we run and can fix. A payment provider, a mail service, a map: not ours.
- What does "their outage" cost us? Slow answers, failed requests, threads and connections stuck waiting. The user did nothing wrong.
- Plan: a stand-in service that fails on command; a client with a time limit, a bounded retry and a fallback; the call after the response, so the user never waits. Then versioning, CORS and what a gateway is for.

## Concepts

- Coupling: a dependency's failure becomes ours. Keyword: blast radius.
- The stand-in: a separate container that misbehaves on command. Keyword: fault injection.
- Timeouts: httpx has connect, read, write and pool, and no total; `asyncio.timeout` caps each attempt at 2 s. Keyword: hard cap.
- Retry: timeouts, connection errors, `5xx`; never a `4xx`. Keyword: could it heal?
- Bounded: three attempts, 0.2 s then 0.4 s. A retried `POST` may arrive twice. Keyword: duplicates.
- Fallback: log without the body, return `False`. Keyword: degrade, do not fail.
- After the response: a background task, after the commit, with plain strings. Keyword: nobody waits.
- One client: `AsyncClient` made in the lifespan, closed on shutdown, reached by a dependency. Keyword: connection pool.
- `respx` for the unit tests, the real stand-in for the check. Keyword: no real network.
- CORS and versioning: exact origins only; `/api/v1`, breaking changes, `Deprecation`, `Sunset`, a gateway. Keyword: browsers and clients.

## Lab walkthrough

Start in the copied lab 16 folder with the ten starter files and `.env` in place. In the first terminal run `docker compose up -d --wait db notify`, `uv run alembic upgrade head` and then `uv run uvicorn app.main:app --reload --no-proxy-headers`, and leave the server running; the second terminal is for everything else. Reload the server's log after each save; the database keeps its rows, so `--reload` loses nothing. Use `--no-cov -p no:randomly` on every partial pytest run. Steps 8 onward need the database (it is up).

1. The other service, before any code (0 lines).
   - **Type:** nothing. In the second terminal `docker compose ps` (two services, both healthy), open `http://127.0.0.1:8100/docs`: `POST /notifications`, `GET /notifications`, `/_control`. Then `uv run python -m scripts.finish_task`.
   - **Say:** "somebody else's API."
   - **See:** `PATCH answered 200 in 0.0x s` and `calls=0 received=0` on every line: our API knows nothing about the stand-in yet.
2. Settings (17 lines).
   - **Type:** in `app/config.py`: change the typing import to `from typing import Annotated, Self`, and the pydantic imports to add `field_validator`, and `NoDecode` from `pydantic_settings` (save). Under `db_port` add `notify_port: int = 8100` (save). After `export_delay_seconds` add `notify_base_url: str = "http://localhost:8100"`, a comment line and `cors_origins: Annotated[list[str], NoDecode] = []`, then `@field_validator("cors_origins", mode="before")`, `@classmethod` and `def split_origins(cls, value: object) -> object:` that splits a string on commas, strips spaces and a trailing slash, and raises `ValueError("list each origin exactly; a wildcard is not accepted")` when the list holds `"*"` (save). In `build_database_url`, above `return self`, `if "notify_base_url" not in self.model_fields_set:` and the line that sets it to `f"http://localhost:{self.notify_port}"` with a comment (the same pattern as the database URL) (save).
   - **Say:** "the URL follows the port."
   - **See:** `uv run pytest tests/unit/test_settings_and_cors.py -k "notification_url or cors_origins or wildcard" --no-cov -p no:randomly -q` prints `5 passed, 4 deselected`. `NoDecode` is why `CORS_ORIGINS=a,b` works: without it pydantic-settings would expect JSON.
3. Dependencies (2 lines).
   - **Type:** `uv remove --dev httpx`, `uv add httpx==0.29.0` and `uv add --dev respx==0.23.1`; then `uv export --no-hashes --no-dev -o requirements.txt`.
   - **Say:** "httpx is runtime now."
   - **See:** `uv tree --depth 1` lists `httpx v0.29.0` among the project's own dependencies and `respx v0.23.1 (group: dev)`. Until now httpx was a test tool; `requirements.txt` (without dev) has it now.
4. The first test (8 lines).
   - **Type:** at the end of `tests/unit/test_notification_client.py` (the starter's fixture `notification_client` is already there): `async def test_a_notification_is_posted_once(respx_mock: respx.MockRouter, notification_client: NotificationClient):`, `route = respx_mock.post(URL).respond(202)`, the `assert await notification_client.task_completed("a@example.com", "Ship it") is True`, `assert route.call_count == 1`, `sent = json.loads(route.calls.last.request.content)` and an assert that `sent` equals `{"user_email": "a@example.com", "message": 'Task "Ship it" is done'}`.
   - **Say:** "red before green."
   - **See:** `uv run pytest tests/unit/test_notification_client.py --no-cov -p no:randomly -q` stops with `ImportError: cannot import name 'notifications' from 'app.services'`. Say what `respx_mock` is: any httpx call in the test goes to the mock, and an unmocked URL raises, so no test touches the network.
5. The client, top half (20 lines).
   - **Type:** new file `app/services/notifications.py`: a one-line docstring, `import asyncio`, `import logging`, `import httpx`, `logger = logging.getLogger("app.notifications")`, a comment (httpx limits each phase on its own and has no total; `ATTEMPT_SECONDS` caps a whole attempt), `TIMEOUT = httpx.Timeout(connect=0.5, read=1.5, write=0.5, pool=0.5)`, `ATTEMPT_SECONDS = 2.0`, `BACKOFF_SECONDS = (0.2, 0.4)` with a comment (the pauses between attempts), `class NotificationClient:` with a docstring (one shared client; its methods never raise), `__init__(self, http: httpx.AsyncClient)`, and `async def task_completed(self, user_email: str, task_title: str) -> bool:` that builds the `body` dictionary (`user_email`, and `message` as `f'Task "{task_title}" is done'`), and in `try:` returns `await self.deliver(body)`, `except Exception:` logs with `logger.exception("Notification failed unexpectedly")` and a comment (the body is never logged) and returns `False` (save).
   - **Say:** "never raises."
   - **See:** `uv run pytest tests/unit/test_notification_client.py -k posted_once --no-cov -p no:randomly -q`: `assert False is True`, and in the captured log `Notification failed unexpectedly` with `AttributeError: 'NotificationClient' object has no attribute 'deliver'`. The fallback already works: the missing method did not raise out of `task_completed`.
6. The client, bottom half: attempts, retry, fallback (20 lines).
   - **Type:** in the class, `async def deliver(self, body: dict[str, str]) -> bool:`, `attempts = len(BACKOFF_SECONDS) + 1`, `for attempt in range(1, attempts + 1):`, `try:` with `async with asyncio.timeout(ATTEMPT_SECONDS):` and `response = await self.http.post("/notifications", json=body)`; `except (httpx.TimeoutException, httpx.NetworkError, TimeoutError) as error:` with `reason = type(error).__name__` and a comment (timeouts and connection errors: worth another go); `else:` with `if response.is_success:` and `return True`, `reason = f"status {response.status_code}"`, `if response.status_code < 500:` with a comment (a 4xx says our request is wrong), `logger.error("Notification rejected (%s); not retrying", reason)` and `return False`; then, after the `try`, `logger.warning("Notification attempt %d of %d failed (%s)", attempt, attempts, reason)`, `if attempt < attempts:` and `await asyncio.sleep(BACKOFF_SECONDS[attempt - 1])`; after the loop `logger.error("Notification given up after %d attempts (%s)", attempts, reason)` and `return False` (save).
   - **Say:** "retry what can heal."
   - **See:** `uv run pytest tests/unit/test_notification_client.py --no-cov -p no:randomly -q` prints `12 passed`. Open the three-failures test: `route.call_count == 3`, the recorded pauses `[0.2, 0.4]`, four log lines and none of them holds the title or the address. The 4xx test is parametrized over five statuses: one call each, no pause.
7. The shared client in the lifespan, and the dependency (12 lines).
   - **Type:** in `app/main.py`: `import httpx` above the fastapi import, `from app.config import get_settings` and `from app.services.notifications import TIMEOUT, NotificationClient` below the others (save). In `lifespan`, above `yield`: `settings = get_settings()`, `async with httpx.AsyncClient(base_url=settings.notify_base_url, timeout=TIMEOUT) as http:`, `app.state.notifier = NotificationClient(http)` with a comment (one client, closed when the app stops) and the `yield` indented under the `async with`; the `await engine.dispose()` stays below it (save). In `app/api/v1/deps.py`: `Request` added to the fastapi import and `from app.services.notifications import NotificationClient` (save); then, below `EmailSenderDep`, `def get_notifier(request: Request) -> NotificationClient:` returning `request.app.state.notifier` with a comment (made in the lifespan; tests override this function), and `NotifierDep = Annotated[NotificationClient, Depends(get_notifier)]` (save).
   - **Say:** "one client for everyone."
   - **See:** the server log restarts and ends with `Application startup complete`; `uv run pytest tests/unit/test_settings_and_cors.py -k lifespan --no-cov -p no:randomly -q` prints `1 passed, 8 deselected`: the client exists inside the lifespan and `is_closed` after it. Nothing calls it yet.
8. The test seam (12 lines).
   - **Type:** in `tests/conftest.py`: `from app.api.v1.deps import get_notifier` above the `app.config` import and `FakeNotifier` added to the import from `tests.fakes` (save); a fixture below `email_sender`: `@pytest.fixture`, `def fake_notifier() -> FakeNotifier:` and `return FakeNotifier()` (save); in `app_under_test` the parameter `fake_notifier: FakeNotifier,` (the parameter list now goes over several lines) and `app.dependency_overrides[get_notifier] = lambda: fake_notifier` with a comment (never the network), and the word `notifier` in the docstring (save).
   - **Say:** "tests never call out."
   - **See:** `uv run pytest tests/test_tasks_crud.py --no-cov -p no:randomly -q` prints `27 passed`: the suite still runs, now with a fake notifier in place. Say why this comes before the routes use it: `ASGITransport` does not run the lifespan, so without the override the first route to ask for the notifier would find no `app.state.notifier`.
9. Wire it in: the helper and the create route (24 lines).
   - **Type:** in `app/api/v1/tasks.py`: add `BackgroundTasks` to the fastapi import; `CurrentUser, NotifierDep` to the deps import; `from app.models.user import User`, `TaskStatus` to the schema import and `from app.services.notifications import NotificationClient` (save). Below `TaskDep`, `def notify_when_done(` with the parameters `background: BackgroundTasks`, `notifier: NotificationClient`, `user: User`, `task: Task` and `was_done: bool` (one per line), `) -> None:`, a docstring, `if task.status == TaskStatus.DONE and not was_done:` and `background.add_task(notifier.task_completed, user.email, task.title)` with a comment (plain strings only) (save). In `create_task` add the parameters `background: BackgroundTasks`, `notifier: NotifierDep` and `user: CurrentUser` (the signature goes over several lines) and, below `task = await repository.create(body)`, `notify_when_done(background, notifier, user, task, was_done=False)` (save).
   - **Say:** "after the response."
   - **See:** `uv run pytest tests/test_task_notifications.py -k creating --no-cov -p no:randomly -q` prints `2 passed, 6 deselected`: a task created `done` notifies once, an open task nobody. The whole file still shows `3 failed, 5 passed`: patch and put are not wired. Say what `add_task` receives: two strings, copied now; the request's session is closed by the time the task runs.
10. Replace and patch (24 lines).
   - **Type:** in `replace_task` and in `update_task`, the same three additions to the signature (`background: BackgroundTasks`, `notifier: NotifierDep`, `user: CurrentUser`, one per line, and the parameters of the function one per line too), then the body: `was_done = task.status == TaskStatus.DONE`, `task = await repository.replace(task, body)` (`update` in the other), `notify_when_done(background, notifier, user, task, was_done)` and `return task` (save once per route).
   - **Say:** "only when it becomes done."
   - **See:** `uv run pytest tests/test_task_notifications.py --no-cov -p no:randomly -q` prints `8 passed`. The live run: `uv run python -m scripts.notify_control reset`, then `uv run python -m scripts.finish_task 2`: `PATCH answered 200 in 0.0x s` and `calls=1 received=1`. Open the stand-in's `GET /notifications` in the browser: the message `Task "Write the report" is done` for `finisher@example.com`.
11. CORS (10 lines).
   - **Type:** in `app/main.py`: `from fastapi.middleware.cors import CORSMiddleware` below the fastapi import (save). In `create_app`, below `document_problem_media_type(app)`: `origins = get_settings().cors_origins`, `if origins:` with a comment (no origins configured, no CORS headers at all), `app.add_middleware(`, `CORSMiddleware,`, `allow_origins=origins,` with a comment (exact origins; credentials are not allowed, so no wildcard), `allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],`, `allow_headers=["Authorization", "Content-Type"],`, `expose_headers=["Location", "Retry-After"],` and `)` (save).
   - **Say:** "exact origins only."
   - **See:** `uv run pytest tests/unit/test_settings_and_cors.py --no-cov -p no:randomly -q` prints `9 passed`: a configured origin gets `access-control-allow-origin` in the preflight, another origin gets none, and without any configured origin there is no CORS at all. To set it, `CORS_ORIGINS=http://localhost:3000,http://localhost:5173` in `.env`: comma-separated, no `*`.
12. Make the other side misbehave (0 lines).
   - **Type:** nothing. In the second terminal, with the server log visible: `uv run python -m scripts.notify_control fail_next=2` then `uv run python -m scripts.finish_task 3`; then `uv run python -m scripts.notify_control reset`, `uv run python -m scripts.notify_control delay_ms=3000` and `uv run python -m scripts.finish_task 9`; then `uv run python -m scripts.notify_control reset`, `docker compose stop notify`, `uv run python -m scripts.finish_task 2` and `docker compose start notify`.
   - **Say:** "the PATCH never notices."
   - **See:** every `PATCH` answers `200` in about 0.02 s. Two failures: the log shows `attempt 1 of 3 failed (status 503)` and `attempt 2 of 3 failed (status 503)`, and the script ends at `calls=3 received=1`. Slow: three `ReadTimeout` lines and `given up after 3 attempts` at about six seconds, and `calls=3`. Gone: three `ConnectTimeout` lines, `given up`, and the script says `the notification service does not answer`. The task is `done` in all three.
13. Versioning, and what did not change (0 lines).
   - **Type:** nothing. Open `docs/api-versioning.md` and walk the headings: URL versioning, breaking and non-breaking with the examples from this API, contract version against URL version, the `Deprecation` and `Sunset` headers, a gateway. Then `uv run python -m scripts.export_openapi`, `uv run python -m scripts.contract_check contract/openapi.yaml openapi.json` and `uv run pytest --no-cov -q`.
   - **Say:** "what a client may rely on."
   - **See:** `wrote openapi.json` and the check ends `OK: the API keeps the contract's promises`: nothing public changed, so the document is the same file as in lab 16 and the version stays `1.1.0`. The suite prints `171 passed`. In the document: `Deprecation: @1788134400`, `Sunset: Fri, 31 Dec 2027 23:59:59 GMT`, and the gateway paragraph (what it adds, and that authorization and validation stay in the API).

## Break it on purpose

- No time limit. In `app/main.py` change `timeout=TIMEOUT` to `timeout=None` and in `app/services/notifications.py` change `ATTEMPT_SECONDS = 2.0` to `ATTEMPT_SECONDS = None` (2 lines). Run `uv run python -m scripts.notify_control delay_ms=10000` and `uv run python -m scripts.finish_task 13`. Say: "wait for as long as it takes." The `PATCH` still answers in 0.02 s, because the call is a background task, but `received` stays `0` until about ten seconds and the log shows nothing in the meantime: a task sits there for the whole delay, and with a service that never answers, for ever. The slow service did not slow the request; it held a task, a connection and its memory. Undo both edits and run the same two commands: the log shows three `ReadTimeout` lines and `given up` at about six seconds, whatever the delay. Run `uv run python -m scripts.notify_control reset` after each try.
- Retry a 400. Run `uv run python -m scripts.notify_control fail_next=1000 fail_status=400`. In `app/services/notifications.py` change `if response.status_code < 500:` to `if False:`, `attempts = len(BACKOFF_SECONDS) + 1` to `attempts = 1_000_000` and `BACKOFF_SECONDS[attempt - 1]` to `BACKOFF_SECONDS[-1]` (3 lines). Run `uv run python -m scripts.finish_task 6`. Say: "a 400 will not heal." `calls` climbs by about two a second (3, 7, 10, 13, 16 in six seconds) and the log counts `attempt 17 of 1000000 failed (status 400)`; it never stops by itself. Send `uv run python -m scripts.notify_control reset` and it ends, because the stand-in finally answers. Undo the three edits and try again: `calls=1` however long you watch, and `fail_next` has gone from 1000 to 999: one call, no retry, and the notification is dropped with a log line. Reset the stand-in.

## Recap and next lesson

- Someone else's API fails, slows and disappears. The client needs a time limit, a bounded retry for what can heal, and a fallback that never raises.
- The call runs after the response and after the commit, with plain values, so the user never waits for it.
- One shared client from the lifespan; tests replace it (a fake in the route tests, `respx` in the client tests).
- Versioning is a promise: `/api/v1`, what counts as breaking, `Deprecation` and `Sunset`; CORS lists exact origins; a gateway offloads, it does not replace.
- Next: lesson 18, Docker, CI/CD and deployment: the API and its stand-in in one Compose file, and a pipeline that runs these tests.

## Timing

- Opening: 2 min
- Concepts: 8 min
- Lab walkthrough: 15 min
- Break it on purpose: 4 min
- Recap and next lesson: 2 min
