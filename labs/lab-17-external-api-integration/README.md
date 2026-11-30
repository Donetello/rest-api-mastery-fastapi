# Lab 17: calling another API, and surviving it

Until now the API only talked to its own database. Here it calls **somebody else's API**: when a task becomes `done`, it tells a
notification service. The lesson is not the call, it is everything around it: a service you do not control can be slow, wrong or
gone, and your API must not follow it down. The behaviour of the public API is lab 16's; `openapi.json` and the contract check are
unchanged.

**The notification service is a stand-in.** `notification_service/` is a tiny separate FastAPI app (its own `Dockerfile`, started by
Compose as the service `notify`) that plays "somebody else's API". It keeps what it receives in memory, and its `/_control`
endpoint lets you make it fail or answer slowly on purpose. **Nothing in this lab calls the public internet**: the stand-in runs on
your machine, published on `127.0.0.1` only.

Docker Desktop (or Docker Engine with the Compose plugin) must be running.

## What it adds

| File | Purpose |
|---|---|
| `notification_service/main.py`, `Dockerfile` | the stand-in: `POST /notifications` (202), `GET /notifications` (what it received), `GET` and `POST /_control` (`fail_next`, `fail_status`, `delay_ms`, `reset`). Pinned base image, non-root user |
| `compose.yaml` | the service `notify`, built from that folder, published as `127.0.0.1:${NOTIFY_PORT:-8100}:8000`, with a healthcheck |
| `app/services/notifications.py` | `NotificationClient` on one shared `httpx.AsyncClient`: a time limit, at most three attempts, a fallback; `task_completed(user_email, task_title) -> bool` never raises |
| `app/main.py` | the lifespan creates the shared client and closes it on shutdown; CORS middleware, only when origins are configured |
| `app/api/v1/deps.py` | `get_notifier` and `NotifierDep`: the client reached through a dependency, so tests override it |
| `app/api/v1/tasks.py` | create, `PUT` and `PATCH` add a background task when a task **becomes** `done` (not when it already was) |
| `app/config.py` | `notify_base_url`, `notify_port`, `cors_origins` |
| `docs/api-versioning.md` | URL versioning, breaking changes, `Deprecation` and `Sunset`, contract versus URL version, what a gateway adds |
| `scripts/notify_control.py`, `scripts/finish_task.py` | make the stand-in misbehave, and finish a task while watching what the stand-in sees |
| `tests/unit/test_notification_client.py` | the client against a mocked service with `respx`: success, retry then success, give up after three, no retry of a 4xx, timeouts, the total budget, logs without the message |
| `tests/test_task_notifications.py` | when the notification is and is not sent; a dead service does not fail the request |
| `tests/unit/test_settings_and_cors.py` | the URL derived from `NOTIFY_PORT`, the origin list, preflight for a configured origin only, the lifespan |
| `pyproject.toml` | `httpx` is now a runtime dependency (it was a test tool); `respx` (dev) mocks the service |

## How it works

- **A call to somebody else is a call that can fail.** `NotificationClient.task_completed` makes at most **three attempts**,
  pausing **0.2 s** and then **0.4 s**. It retries only what may work next time: a timeout, a connection error, a `5xx`. A `4xx`
  means *our* request is wrong, and sending it again will not make it right, so it is never retried. After the last failure it logs
  and returns `False`. It returns `True` or `False` and never raises.
- **Time limits are explicit.** `httpx.Timeout(connect=0.5, read=1.5, write=0.5, pool=0.5)` limits each phase of a request, but httpx
  has no total: a server that sends one byte every second would never trip a read timeout. So each attempt also runs inside
  `asyncio.timeout(2.0)`, the overall 2 seconds. Without a limit, a call to a hanging service waits for ever.
- **The user never waits for it.** The call is made by `BackgroundTasks`, after the response, and after the request's transaction
  has committed (the session dependency has `scope="function"`). A dead or slow service costs a background task a few seconds, not a
  request. The e-mail of the user and the title of the task are copied into plain strings before the background task is added: no
  ORM object crosses into it.
- **Only a change to `done` sends.** `POST` with status `done`, and `PUT` or `PATCH` that moves a task to `done`; not a task that was
  already `done`, not any other change.
- **The logs say what happened, not what was said.** One warning per failed attempt, one error when the client gives up; never the
  message body or the e-mail address.
- **One client for the whole app.** The lifespan makes the `httpx.AsyncClient` (a connection pool) and closes it on shutdown. Routes
  get the `NotificationClient` through `get_notifier`; tests replace it with a fake or point it at a `respx` mock.
- **CORS is off by default.** `CORSMiddleware` is added only when `CORS_ORIGINS` is not empty. It is a comma-separated list of exact
  origins in `.env` (`CORS_ORIGINS=http://localhost:3000,http://localhost:5173`); a `*` is refused when the settings load, and
  credentials are not allowed (the API uses a bearer token, not cookies). A preflight from a configured origin gets the headers; any
  other origin gets none.
- **Settings.** `NOTIFY_BASE_URL` defaults to `http://localhost:8100`; when `NOTIFY_PORT` is set and `NOTIFY_BASE_URL` is not, the URL
  follows the port (the same pattern as `DB_PORT`).

## Start it

From this folder, copy the settings file (PowerShell: `Copy-Item .env.example .env`; bash or zsh: `cp .env.example .env`). Then:

```
docker compose up -d --wait db notify
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --no-proxy-headers
```

The first start builds the stand-in's image. If a port is taken, set `DB_PORT` or `NOTIFY_PORT` in `.env`.

## See it working

In a second terminal. Each run of the script creates a task, marks it done, prints how long the `PATCH` took, and shows what the
stand-in has received, once a second:

```
uv run python -m scripts.finish_task
```

`PATCH answered 200 in 0.0x s` and `calls=1 received=1`. Now make the other side misbehave (`reset` puts it right again):

```
uv run python -m scripts.notify_control fail_next=2
uv run python -m scripts.finish_task
uv run python -m scripts.notify_control reset
uv run python -m scripts.notify_control delay_ms=10000
uv run python -m scripts.finish_task 8
uv run python -m scripts.notify_control reset
```

With `fail_next=2` the server's log shows two warnings and the stand-in ends with `calls=3 received=1`. With a slow service the `PATCH`
still answers in a few hundredths of a second, the log shows three timeouts and `given up after 3 attempts`, and `received` stays `0`
for the call that was cut off. `fail_next=5 fail_status=400` shows `calls=1`: a 400 is not retried. Stop the stand-in (`docker compose
stop notify`), run the script again: the `PATCH` is still `200`. `docker compose start notify` brings it back. (The script signs in once
per run and the API allows five sign-ins a minute per address; wait a minute if you see a `429`.)

The tests need the database, not the stand-in:

```
uv run pytest
```

About 171 pass, coverage about 98% (the gate is 85%). Run the repository's own check from the repository root:

```
uv run --project checks pytest checks/test_lab_17.py -v
```

It starts this lab with the stand-in in Docker, stops the stand-in to prove the `PATCH` stays fast, makes it fail twice, slow and
reject with a 400, checks the preflight for one configured origin and not another, and runs this lab's suite.

## Reset

Stop the server with Ctrl+C. `docker compose down` stops the database and the stand-in and keeps the data; to delete the data too:

```
docker compose down -v
docker compose up -d --wait db notify
```

## starter/

Copy it over the lab 16 folder before you start; nothing in it changes what the API does until the code that uses it is typed.

| File | What it is |
|---|---|
| `starter/notification_service/main.py`, `Dockerfile` | the stand-in service |
| `starter/compose.yaml` | lab 16's compose file plus the `notify` service |
| `starter/docs/api-versioning.md` | the versioning walk-through document |
| `starter/scripts/notify_control.py`, `starter/scripts/finish_task.py` | the two helper scripts of "See it working" |
| `starter/tests/fakes.py` | lab 16's fakes plus `FakeNotifier` |
| `starter/tests/unit/test_notification_client.py` | the client's tests, without the one typed live (`test_a_notification_is_posted_once`) |
| `starter/tests/test_task_notifications.py` | when the notification is and is not sent |
| `starter/tests/unit/test_settings_and_cors.py` | the settings, CORS and lifespan tests |

The test files import code that is typed during the lesson, so run them only from the step that names them.
