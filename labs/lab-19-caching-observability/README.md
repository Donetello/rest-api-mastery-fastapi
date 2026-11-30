# Lab 19: performance, caching and observability

Lab 18 put the API in a container. This lab makes it **faster** (Redis caches the two task reads, per user), **shared** (the rate
limiter keeps its counters in Redis, so they survive a restart and are the same for every process) and **observable** (a request id
on every response and log line, JSON logs without secrets, Prometheus metrics, a readiness route that names what is down). Nothing
else about the API changes: the contract check is as strict as before, and `contract/pending.txt` is now empty because
`GET /api/v1/health/ready` exists.

Docker Desktop (or Docker Engine with the Compose plugin) must be running.

## What it adds

| Where | What |
|---|---|
| `compose.yaml` | a service `redis` (pinned image, healthcheck, published on `127.0.0.1:${REDIS_PORT:-6379}` only, **no volume and no persistence**: a cache is allowed to be empty); the `api` waits for it to be healthy and gets `REDIS_URL=redis://redis:6379/0`; a service `loadtest` (k6, only started on purpose) |
| `app/core/redis_client.py` | one `redis-py` asyncio client per application, created in the lifespan and closed on shutdown, with **0.5 s socket timeouts and no retries** (the library retries with back-off by default, which would make a dead Redis cost seconds per request) |
| `app/core/cache.py` | `TaskCache`: `key_for`, `get`, `set`, `invalidate_user`. Never raises; a Redis error is logged (once per request) and the API answers from the database |
| `app/api/v1/tasks.py` | `GET /tasks` and `GET /tasks/{id}` use the cache and answer `X-Cache: hit` or `miss`; POST, PUT, PATCH and DELETE forget the caller's cached pages |
| `app/core/rate_limit.py` | `RedisStore` (a Lua script), `choose_store` (Redis when it answers at start-up), and what each limiter does when Redis is down |
| `app/core/logging.py`, `middleware.py` | `configure_logging`, the request-id middleware and the access-log middleware |
| `app/core/metrics.py` | `GET /metrics` and the request counter and latency histogram |
| `app/api/v1/health.py` | `GET /api/v1/health/ready` (database and Redis) next to the unchanged liveness route `GET /api/v1/health` |
| `loadtest/` | a k6 script and the commands to run it from Docker, with the numbers measured here |
| `tests/` | the new tests; the ones that existed before use in-memory fakes and need no Redis |

## Start it

Copy the settings file (PowerShell: `Copy-Item .env.example .env`; bash or zsh: `cp .env.example .env`). Then:

```
docker compose up -d --build --wait
docker compose exec api python -m app.seed
```

`http://127.0.0.1:8000/docs` is the API. Sign in as `alice@example.com` with `Password123!` (the seed's fake password), then call
`GET /api/v1/tasks` twice and look at the `X-Cache` header. If a port is taken, set `API_PORT`, `DB_PORT`, `NOTIFY_PORT` or
`REDIS_PORT` in `.env`.

The way of the earlier labs still works, with Redis as one more container:

```
docker compose up -d --wait db notify redis
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --no-proxy-headers
```

On the host the API reaches Redis at `redis://127.0.0.1:$REDIS_PORT/0` (set `REDIS_URL` to change it). It says `127.0.0.1` and not
`localhost` on purpose (the database and the notification service use `127.0.0.1` too): on Windows `localhost` resolves to `::1` first, Docker does not listen there, and a 0.5 s connect timeout
gives up before it tries `127.0.0.1`. Set `LOG_FORMAT=console` in `.env` for readable log lines while you work; the default is one JSON
object per line.

## Tests

`uv run pytest` needs `docker compose up -d --wait db redis` (database `taskapi_test`, and **Redis database 15**, which the tests
empty before each test that uses it; they refuse to run against any other number). The tests that existed before (routes, auth,
errors, ...) replace the cache and Redis with in-memory fakes, so they would pass without Redis; the new tests of `TaskCache` and
`RedisStore` talk to the real one, because the interesting part of a Lua script and of `SET ... EX` is what Redis does with them. When
Redis is missing the suite says so and how to start it. About 240 pass, coverage about 98% (the gate is 85%).

## Decisions

- **When the cache is told: after the commit.** A write bumps the user's version counter only once its transaction is committed
  (`get_session` runs the hooks a route registered after `commit()`). Bumped before the commit, a read arriving in between would miss, read the
  old rows and cache them under the *new* version: stale data until it expires.
- **What a cached value is:** the serialised response body, exactly as it was sent. The key is `tasks:<user id>:v<version>:<hash of the
  path and the sorted query>`, so `?a=1&b=2` and `?b=2&a=1` share an entry and nobody shares one with anybody else. A bump leaves the old
  entries to expire (`CACHE_TTL_SECONDS`, 60). Errors are never cached, and neither is anything for a request without a valid token
  (those never reach the cache). If Redis is down at the moment of a write, that user's old pages stay readable until they expire:
  the TTL is the bound.
- **Atomic count and expiry: a Lua script.** `INCR` and then `EXPIRE` from the client could be separated by a crash and leave a counter that
  never expires. The script does both in one step on the server, and also gives a key without an expiry one (the self-healing case).
- **Which store, at start-up: Redis if it answers, otherwise in memory, with a logged warning.** The API still starts without Redis (a
  developer running only the database), counting in memory, per process. It does not switch back by itself: restart the API once Redis is up.
  The alternative, failing closed at start-up, would make Redis a hard dependency of the whole API.
- **When Redis dies mid-flight:** the **API limiter fails open** (the requests go through, a warning is logged, no `X-RateLimit-*`
  headers: it protects capacity, and an outage must not become a second one) and the **login limiter fails closed** (a 503 problem
  document: without a counter nobody may guess passwords). Both are tested. The 503 is not listed in the OpenAPI document for login: the
  contract has no such response and the contract check is strict.
- **A dead Redis costs one timeout per request, not several.** After the first failure in a request the rest of that request does not
  wait for Redis again (about 0.5 s instead of 1.5 s on a write).
- **Request id:** `X-Request-ID` is accepted if it is 1 to 64 of `A-Za-z0-9._-`, otherwise a new one (32 hex characters) is made. It is
  echoed on every response, error responses included (the generic 500 handler runs outside the middleware and adds it itself), and bound to
  every log line through a `ContextVar`.
- **The access log** has `method`, `path`, `status`, `duration_ms` and `user_id` when known. **Never** the query string, the headers
  (`Authorization`, `Cookie`) or a body, so a password or token cannot get in. Health and metrics requests are logged at debug level so
  probes do not flood the log. uvicorn's own lines go through the same formatter; its access log is switched off in favour of ours.
- **Metrics:** `prometheus-client` and a small pure ASGI middleware. The label is the route template (`/api/v1/tasks/{task_id}`, never
  `/api/v1/tasks/7`); a path that matches no route is `unmatched`, so a scanner cannot create a series per URL. `/metrics` is not in the
  OpenAPI document and is not counted itself. **In production `/metrics` must be reachable only from the monitoring network**: it is
  unauthenticated and shows your routes and traffic. Publish the API's port to the public through a proxy that does not forward `/metrics`,
  or put it on a second, internal port. `deploy/README.md` says the same.
- **Health:** `GET /api/v1/health` is liveness and answers exactly `{"status": "ok"}` without touching anything. `GET /api/v1/health/ready`
  asks the database and Redis (1 s each, at the same time) and answers 200 `{"status": "ok"}`, or 503 as a problem document whose `detail`
  names what did not answer. The compose healthcheck and the Dockerfile `HEALTHCHECK` stay on liveness, and so does `render.yaml` (why:
  `deploy/README.md`).

## See it working

- `docker compose ps`: `api`, `db`, `notify` and `redis` all `healthy`.
- Cache: sign in, then `GET /api/v1/tasks` twice: `X-Cache: miss`, then `hit`. `PATCH` a task, read again: `miss`.
  `docker compose exec redis redis-cli --scan --pattern "tasks:*"` lists the keys.
- Rate limit in Redis: `docker compose exec redis redis-cli --scan --pattern "ratelimit:*"`; `docker compose restart api` and the
  `X-RateLimit-Remaining` header carries on counting where it was.
- Redis down: `docker compose stop redis`. The API still answers (`X-Cache: miss`), `GET /api/v1/health` is 200, `GET /api/v1/health/ready`
  is 503 and says `redis`, a login is refused with 503. `docker compose start redis` and it recovers.
- Logs: `docker compose logs -f api`; send `X-Request-ID: my-trace-1` and find it in the line (`uv run python -m scripts.probe api/v1/nothing-here --request-id my-trace-1`).
- Metrics: `uv run python -m scripts.probe metrics --grep http_request_duration_seconds_count`.
- Readiness: `uv run python -m scripts.probe api/v1/health/ready`.
- Load test: `loadtest/README.md`. Measured here (20 users for 20 s against one API process, the first 5000-task user, `limit=100`): cache off
  about **230 requests a second, 85 ms on average, 115 ms at the 95th percentile**; cache on about **400 requests a second, 50 ms
  on average, 60 ms at the 95th percentile**, 100% hits. Yours will differ; the ratio should not.
- The repository's check: from the repository root, `uv run --project checks pytest checks/test_lab_19.py -v`. It starts the whole stack, stops
  Redis and restarts the API in it, and runs this lab's suite.

## Reset

`docker compose down -v` stops everything and deletes the database. Redis has no volume to delete. `docker compose build --no-cache api`
rebuilds the image.

## starter/

Copy it over the lab 18 folder before you start. None of it changes what the API does until the step that wires it in; the code the
lesson types is described in `instructor/lesson-19.md`.

| File | What it is |
|---|---|
| `pyproject.toml`, `uv.lock`, `requirements.txt` | lab 18's with `redis==8.2.0` and `prometheus-client==0.26.0` added (what `uv add` does), so the starter files can import them |
| `.env.example` | the new variables: `REDIS_PORT`, `CACHE_ENABLED`, `CACHE_TTL_SECONDS`, `LOG_FORMAT` |
| `compose.yaml` | the `redis` and `loadtest` services and the settings the `api` passes through; the `api` does not wait for Redis yet |
| `app/config.py` | the new settings (inert until used) |
| `app/core/redis_client.py`, `logging.py`, `metrics.py` | the client factory and failure logging, the JSON and console formatters, the metrics middleware and `/metrics` route |
| `app/core/middleware.py` | the access-log middleware, and the request-id middleware without its body (it passes requests through) |
| `app/core/cache.py` | `TaskCache` without its four methods |
| `app/core/rate_limit.py` | `RedisStore` without `hit`, `StoreUnavailable`, `choose_store`; `count_request` and `rate_limit` as in lab 18 (the open/closed rule is typed in the lesson) |
| `app/core/errors.py`, `openapi.py` | `ServiceUnavailableError`, the request id on the 500 answer, the `X-Cache` documentation |
| `app/api/v1/deps.py`, `health.py` | the dependencies for Redis and the cache; `health.py` with its `answers` helper but without the readiness route. The after-commit hook in `app/db/session.py` and the forget-after-commit dependency are typed in the lesson |
| `contract/`, `.github/workflows/ci.yml`, `deploy/README.md`, `render.yaml` | the contract wording, a Redis service for the `test` job, the deployment notes, the Blueprint's `CACHE_ENABLED=false` |
| `loadtest/` | the k6 script, the two environment files, and its README |
| `scripts/cache_demo.py`, `scripts/probe.py` | two small clients for the checkpoints (`probe` takes its path without a leading slash: Git Bash on Windows rewrites one that starts with it) |
| `tests/` | `fakes.py`, `environment.py`, `unit/conftest.py` and every new test file, including `test_lifespan_without_redis.py` (cache off and no Redis, the Render Blueprint's case) |
