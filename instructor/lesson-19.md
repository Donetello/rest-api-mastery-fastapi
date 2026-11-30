# Lesson 19: performance, caching and observability

## Outcome

The student can make the API observable and then faster, in that order. Logs are one JSON object per line and carry a request id that is also in the response; metrics count requests by route template; `GET /api/v1/health/ready` says which dependency is down while `GET /api/v1/health` stays a plain liveness check. Redis caches the two task reads per user under a versioned key that every write invalidates after its commit, and holds the rate-limit counters so they survive a restart. They know what happens when Redis dies (the cache steps aside, the API limiter fails open, the login limiter fails closed), and they have seen a leaking cache key, a stale page and a load test with and without the cache.

## Before recording

- Start folder: a copy of `labs/lab-18-docker-cicd-deploy` (suggested name `task-api`; copy the folder, leave out `.venv` and `starter`). The reference end state is `labs/lab-19-caching-observability`; keep it open in a second window. `lab.toml` is the repository check's configuration and is not part of what you build.
- Starter files, from `labs/lab-19-caching-observability/starter/`, copied in before you start recording (the folder tree keeps its shape; copy the contents, including the files that start with a dot). Say what they are when you copy them; none is typed, and none changes what the API does until the step that wires it in. What the lesson is about is not in the starter: the key and the cache methods, the after-commit hook, the forget-after-commit dependency, the Redis store's `hit` and the limiter's open/closed rule are all typed. The imports for the code you type are already at the top of the files you edit, and where a function is typed (`TaskCache`'s methods, `cached_json`, `RedisStore.hit`, `RequestIdMiddleware`) its signature is there: you type the bodies.
  - `pyproject.toml`, `uv.lock`, `requirements.txt`: lab 18's with `redis==8.2.0` and `prometheus-client==0.26.0` added, so the starter code can import them (this is what `uv add` writes). `.env.example` and `.gitignore`: the new settings, and the demo token file ignored.
  - `app/config.py`: the new settings and the three local URLs on `127.0.0.1` (`REDIS_PORT`, `REDIS_URL`, `CACHE_ENABLED`, `CACHE_TTL_SECONDS`, `LOG_FORMAT`). Say why the host URLs say `127.0.0.1` and not `localhost` (on Windows `localhost` tries `::1` first and waits).
  - `app/core/redis_client.py`: the one client, with 0.5 s timeouts and no retries, and the once-per-request failure log. `app/core/logging.py`: the JSON and console formatters and `configure_logging`. `app/core/metrics.py`: the request counter, the latency histogram, `GET /metrics`.
  - `app/core/middleware.py`: the access-log middleware, and `RequestIdMiddleware` without its body. `app/core/cache.py`: `TaskCache` with its four method signatures. `app/core/rate_limit.py`: lab 18's `count_request` and `rate_limit` (no `store_down`), `StoreUnavailable`, `choose_store`, and `RedisStore` without `hit`. `app/api/v1/health.py`: the liveness route and an `answers` helper, without the readiness route.
  - `app/core/errors.py`, `app/core/openapi.py`, `app/api/v1/deps.py`: `ServiceUnavailableError`, the request id on the generic 500, the `X-Cache` documentation, and the dependencies for Redis and the cache. `app/db/session.py` is lab 18's: no hook yet.
  - `app/api/v1/tasks.py` and `app/main.py`: lab 18's, with the new imports in place and `cached_json` as a signature; `app/api/v1/auth.py`: lab 18's.
  - `compose.yaml`: the `redis` and `loadtest` services and the settings the `api` passes through; the `api` does not wait for Redis yet. `contract/openapi.yaml`, `contract/CHANGELOG.md`, `contract/pending.txt`: the contract's wording, and the pending list as it was.
  - `.github/workflows/ci.yml`: a Redis service for the `test` job. `deploy/README.md` and `render.yaml`: the health-check, Redis and `/metrics` notes, and `CACHE_ENABLED=false` for the Blueprint.
  - `loadtest/tasks.js`, `loadtest/README.md`, `loadtest/loadtest.env`, `loadtest/cache-off.env`: the k6 script, the commands, and the two environment files.
  - `scripts/cache_demo.py` and `scripts/probe.py`: two small clients so the checkpoints work the same in PowerShell and bash (`curl -i` and `curl -H` do not): the first reads the list and the first task twice and prints `X-Cache`, the second prints one path's status, headers and body.
  - `tests/fakes.py`, `tests/environment.py`, `tests/conftest.py`, `tests/unit/conftest.py`: fakes for the cache and Redis, the Redis test database (number 15, emptied by the tests) and the Redis fixtures; `conftest.py` has the new imports and fixtures but does not use them yet.
  - `tests/test_task_cache_routes.py`, `tests/test_rate_limit_store_down.py`, `tests/test_ready.py`, `tests/test_lifespan_without_redis.py` (the Render Blueprint's case: cache off, no Redis), `tests/unit/test_task_cache.py`, `tests/unit/test_redis_store.py`, `tests/unit/test_session_hooks.py`, `tests/unit/test_logging.py`, `tests/unit/test_middleware.py`, `tests/unit/test_metrics.py`, `tests/unit/test_settings_redis.py`, `tests/unit/test_settings_and_cors.py` (lab 18's, with the notification URL on `127.0.0.1`): the new tests, written first. The ones for code that is not typed yet fail (that is the point), so run named files with `--no-cov` and do not run the whole suite before step 14. Red until: `tests/unit/test_task_cache.py` step 8, `tests/unit/test_session_hooks.py` step 11, `tests/test_task_cache_routes.py` step 12, `tests/unit/test_redis_store.py` step 13, `tests/test_rate_limit_store_down.py` step 14; the others (`tests/test_ready.py` from step 4, `tests/unit/test_middleware.py` from step 2, `tests/unit/test_metrics.py` from step 3, `tests/unit/test_logging.py`, `tests/unit/test_settings_redis.py` and `tests/test_lifespan_without_redis.py`) pass from the start or as soon as their step is done.
- Typed by hand: 155 lines on camera in the walkthrough and 1 in "Break it on purpose" (156 in all). `python tools/typed_lines.py 19` counts the 155. Per step: logs 2 (step 1), request id 9 (2), metrics and the Redis client 5 (3), readiness 13 (4), nothing (5), the pending list 1 (6), the key 10 (7), `get`, `set` and `invalidate_user` 19 (8), the list route 20 (9), the item route 15 (10), the after-commit hook 15 (11), writes forget 5 and the test fixtures 8 (12), the Redis store 14 and its wiring 2 (13), open or closed 14 (14), the `api` service 3 (15), nothing (16).
- Setup: copy `.env.example` to `.env` (PowerShell: `Copy-Item .env.example .env`; bash or zsh: `cp .env.example .env`). Ports 8000, 5432, 6379 and 8100 free, or `API_PORT`, `DB_PORT`, `REDIS_PORT` and `NOTIFY_PORT` in `.env`. First terminal, once: `docker compose up -d --wait db notify redis`, `uv sync`, `uv run alembic upgrade head`, `uv run python -m app.seed`, `uv run python -m app.seed --bulk 5000` (for the load test); then `uv run uvicorn app.main:app --reload --no-proxy-headers` and leave it running until step 11. Second terminal: everything else. Pull the images beforehand so the video does not wait: `docker pull redis:8.12.0-alpine3.23` and `docker pull grafana/k6:2.4.0` (75 MB).
- Reset: `docker compose down -v`, delete the folder you recorded in, make a fresh copy of lab 18 with the starter files in place. `docker image prune` removes the images the walkthrough built.
- On screen: editor with the folder tree open (dotfiles visible), two terminals, a browser tab for `/docs` only if you want to show the `X-Cache` header documented, the reference folder.
- Rehearse the lab once on Windows (PowerShell) with Docker running, including all three Break it items, then run the finished lab's check: `uv run --project checks pytest checks/test_lab_19.py -v` from the repository root (about four minutes: it builds the image, starts the stack on free ports, stops Redis and restarts the API in it, and runs this lab's suite against a real Redis).

## Opening

- "It's 3 a.m. and the API is slow. What do you look at first? Right now: nothing. Let's fix that before we make it faster."
- Show the server terminal as it is: uvicorn's plain lines, no ids, no timings. `GET /metrics` is a 404, and so is `GET /api/v1/health/ready`.
- Order of the lesson: see, then speed up, then survive: logs, an id, numbers, readiness; then Redis as a cache, then as the limiter's memory; then break it.

## Concepts

- Observe before you tune: logs, metrics, health are three different questions. Keyword: signals.
- Structured logs: one JSON object per line, fields not sentences. Keyword: `jq`-able.
- Request id: one id in the response header and in every log line, accepted from outside only if it is plain. Keyword: follow one request.
- What never goes in a log: bodies, `Authorization`, `Cookie`, query strings. Keyword: log less.
- Metrics: a counter and a histogram, labelled by method, route template and status. Keyword: bounded labels.
- Liveness against readiness: "is it running" against "can it serve". Keyword: two questions, two routes.
- Cache-aside: look, miss, load, store, with a TTL. Keyword: the database is the truth.
- The key: user, version, hash of path and sorted query. Keyword: Alice is not Bob.
- Invalidation: bump the version after the commit. Keyword: after, not before.
- Redis down: the cache steps aside, the API limiter fails open, the login limiter fails closed. Keyword: fail-open, fail-closed.

## Lab walkthrough

Start in the copied lab 18 folder with the starter files and `.env` in place, the server running with `--reload` in the first terminal. Imports are already there: type the code. Each step ends with something visible. The data is in Postgres, so a reload loses nothing. Paths given to `scripts.probe` have no leading slash, on purpose: Git Bash on Windows rewrites an argument that starts with one.

1. Logs we can read (2 lines).
   - **Type:** in `app/main.py`: the first line of `create_app`, `configure_logging(get_settings().log_format)`, and above `return app`, `app.add_middleware(AccessLogMiddleware)` (save).
   - **Say:** "one object per line."
   - **See:** the server's own lines are JSON now; `uv run python -m scripts.probe api/v1/nothing-here` prints `404 Not Found` and the first terminal shows a line with `"logger": "app.access"`, `"method": "GET"`, `"path": "/api/v1/nothing-here"`, `"status": 404`, `"duration_ms"` and `"request_id": null`. `uv run python -m scripts.probe api/v1/health` leaves no line: probes are logged at debug level.
2. A request id (9 lines).
   - **Type:** in `app/core/middleware.py`, the body of `RequestIdMiddleware.__call__` in place of the pass-through line: `request_id = incoming_request_id(scope) or uuid.uuid4().hex`, `request_id_var.set(request_id)`, the inner `async def send_with_id(message: Message) -> None:` that sets the `X-Request-ID` header on `http.response.start` and then calls `send`, and `await self.app(scope, receive, send_with_id)`; then in `create_app`, above the `AccessLogMiddleware` line a comment (the last one added is the outermost) and below it `app.add_middleware(RequestIdMiddleware)` (save each).
   - **Say:** "one id, every line."
   - **See:** `uv run python -m scripts.probe api/v1/nothing-here --request-id trace-me-42` prints `x-request-id: trace-me-42` and the log line has `"request_id": "trace-me-42"`; without the option the id is 32 hex characters, and it is on the 404 problem document's response too.
3. Metrics, and the Redis client (5 lines).
   - **Type:** in `create_app`, above the comment, `add_metrics(app)` with its comment; in `lifespan`, after the notifier line: `redis = make_redis(settings.redis_url)`, `app.state.redis = redis`, `app.state.cache = TaskCache(redis, settings.cache_ttl_seconds, settings.cache_enabled)`, and after `yield`, `await redis.aclose()` (save).
   - **Say:** "numbers, by route."
   - **See:** `uv run python -m scripts.cache_demo` prints four lines (`X-Cache: -`: nothing is cached yet), then `uv run python -m scripts.probe metrics --grep "http_requests_total{"` prints a line `http_requests_total{method="GET",route="/api/v1/tasks/{task_id}",status="200"}` with a count that grows by 2 per run: two task ids, one series. Open `route_template` in `app/core/metrics.py` (from the starter; say it is the bounded-labels idea) and run `uv run python -m scripts.probe nothing/1`, then `uv run python -m scripts.probe metrics --grep unmatched`: the first line is `http_requests_total{method="GET",route="unmatched",status="404"} 1.0`, not `/nothing/1`.
4. Readiness (13 lines).
   - **Type:** in `app/api/v1/health.py`, under `answers`: the `@router.get("/health/ready", ...)` decorator with `response_model=HealthStatus`, the summary, the response description and `responses=problem_responses(503)`, then `async def ready(session: SessionDep, redis: RedisDep) -> HealthStatus:` with `up = await asyncio.gather(answers(session.execute(text("SELECT 1"))), answers(redis.ping()))`, `failed = [name for name, ok in zip(["database", "redis"], up, strict=True) if not ok]`, `if failed:` raising `ServiceUnavailableError(f"Not ready: {' and '.join(failed)} did not answer.")` and `return HealthStatus(status="ok")` (save).
   - **Say:** "it names what is down."
   - **See:** `uv run python -m scripts.probe api/v1/health/ready` prints `200 OK` and `{"status":"ok"}`; `docker compose stop redis` and the same command prints `503 Service Unavailable` and `"detail": "Not ready: redis did not answer."`, while `api/v1/health` is still `{"status":"ok"}`; `docker compose start redis`.
5. The contract notices (0 lines).
   - **Type:** `uv run python -m scripts.export_openapi`.
   - **Say:** "the contract was waiting."
   - **See:** `uv run python -m scripts.contract_check contract/openapi.yaml openapi.json` ends `PENDING  GET /health/ready: the API builds it, remove it from pending.txt` and `FAILED: 1 difference(s) between the contract and the API`.
6. Nothing pending (1 line).
   - **Type:** in `contract/pending.txt` replace the two lines by one comment line: `# Contract operations the API does not build yet. None: lab 19 added GET /health/ready.` (save).
   - **Say:** "nothing left to build."
   - **See:** the same `contract_check` command now ends `OK: the API keeps the contract's promises`; `uv run python -m scripts.make_postman` rewrites the collection with the new request.
7. The cache key (10 lines).
   - **Type:** first run `uv run pytest tests/unit/test_task_cache.py --no-cov -q`: `8 failed`. Then in `app/core/cache.py`, the body of `key_for`: `if not self.enabled or failed_in_this_request():` returning `None`; a `try` that reads the user's version, `version = await self.redis.get(f"tasks:{user_id}:version") or "0"`, with `except REDIS_FAILURES as error:` calling `log_failure("reading the cache version", error)` and returning `None`; `pairs = sorted(parse_qsl(query, keep_blank_values=True))`, `digest = hashlib.sha256(f"{path}?{urlencode(pairs)}".encode()).hexdigest()[:16]` and `return f"tasks:{user_id}:v{version}:{digest}"` (save).
   - **Say:** "user, version, hash."
   - **See:** `uv run pytest tests/unit/test_task_cache.py --no-cov -q -k "key_names or order"` prints `2 passed, 6 deselected`.
8. Get, set, invalidate (19 lines).
   - **Type:** in `get`: `if key is None or failed_in_this_request():` returning `None`, then `try: return await self.redis.get(key)` with the same `except` and `log_failure("a cache read", error)` returning `None`; in `set`: the same guard returning nothing, `await self.redis.set(key, value, ex=self.ttl_seconds)` and `log_failure("a cache write", error)`; in `invalidate_user`: `if not self.enabled or failed_in_this_request(): return`, `await self.redis.incr(f"tasks:{user_id}:version")` and `log_failure("a cache invalidation", error)` (save).
   - **Say:** "never raises."
   - **See:** `uv run pytest tests/unit/test_task_cache.py --no-cov -q` prints `8 passed`: against the real Redis, including the case where Redis is down and nothing raises.
9. The list route uses it (20 lines).
   - **Type:** in `app/api/v1/tasks.py`: first the body of `cached_json` in place of the `raise` line: `key = await cache.key_for(user.id, request.url.path, request.url.query)`, `body = await cache.get(key)`, `state = "hit" if body is not None else "miss"`, `if body is None:` with `body = (await load()).model_dump_json()` and `await cache.set(key, body)`, `headers = {**response.headers, "X-Cache": state}` and `return Response(body, media_type="application/json", headers=headers)`; then in `list_tasks`'s decorator `responses={200: cache_header(), **problem_responses(422)}`; then replace the signature and body of `list_tasks` in one save: the parameters `request: Request`, `response: Response`, `user: CurrentUser`, `cache: CacheDep`, `repository`, `query`, the return type `Response`, an inner `async def load() -> TaskPage:` holding the two lines that were the body, and `return await cached_json(request, response, user, cache, load)`.
   - **Say:** "look, miss, load, store."
   - **See:** `uv run python -m scripts.cache_demo` prints the list line twice, `X-Cache: miss` then `hit`, with the same titles and `remaining:` counting down (the limiter's headers survive a hit); the two `task` lines still show `X-Cache: -`. `docker compose exec redis redis-cli --scan --pattern "tasks:*"` lists keys like `tasks:1:v0:2b87e77e46e99ecd`: user 1, version 0, a hash.
10. The item route (15 lines).
   - **Type:** in `get_task`: the decorator `responses={200: cache_header(), **problem_responses(404, 422)}` and the function: parameters `task_id: TaskId`, `request`, `response`, `user`, `cache`, `repository`, return type `Response`, an inner `async def load() -> TaskRead:` that gets the task from `repository.get(task_id)`, raises `NotFoundError("Task not found")` when there is none and returns `TaskRead.model_validate(task)`, and `return await cached_json(request, response, user, cache, load)` (save).
   - **Say:** "an error is never cached."
   - **See:** `uv run python -m scripts.cache_demo` now prints the two `task` lines as `X-Cache: miss` then `hit`, with the first task's title.
11. After the commit (15 lines).
   - **Type:** first run `uv run pytest tests/unit/test_session_hooks.py --no-cov -q`: an `ImportError` for `commit_then_run_hooks`. Then in `app/db/session.py`, above `get_session`: `async def commit_then_run_hooks(session: AsyncSession) -> None:` with its docstring, `await session.commit()` and `for hook in session.info.pop("after_commit", []): await hook()`, and in `get_session` replace `await session.commit()` by `await commit_then_run_hooks(session)`; then in `app/api/v1/deps.py`, under `TaskRepositoryDep`: `def forget_cached_tasks_after_commit(session: SessionDep, user: CurrentUser, cache: CacheDep) -> None:` with its docstring (forgetting before the commit lets a read in between cache the old data under the new version), `session.info.setdefault("after_commit", []).append(lambda: cache.invalidate_user(user.id))` and `InvalidatesTasks = Depends(forget_cached_tasks_after_commit)` (save each).
   - **Say:** "after, not before."
   - **See:** `uv run pytest tests/unit/test_session_hooks.py --no-cov -q` prints `1 passed`: the hook ran after the commit. `uv run python -m scripts.cache_demo` still works: nothing uses the dependency yet.
12. Writes forget (13 lines).
   - **Type:** in `app/api/v1/tasks.py`: `InvalidatesTasks,` in the import from `app.api.v1.deps`, and one line `dependencies=[InvalidatesTasks],` in the decorators of `create_task`, `replace_task` and `update_task` (after `response_model=TaskRead,`) and `delete_task` (after `status_code=204,`) (save). Then in `tests/conftest.py`: `commit_then_run_hooks` in the import from `app.db.session`, the `fake_cache` and `fake_redis` parameters of `app_under_test`, `commit_then_run_hooks(session)` in place of `session.commit()` in `get_test_session` with `session.info.pop("after_commit", None)` under `except`, the two lines `app.dependency_overrides[get_cache] = lambda: fake_cache` and `app.dependency_overrides[get_redis] = lambda: fake_redis`, and the docstring's new words (save). Then `uv run python -m scripts.export_openapi`.
   - **Say:** "every write forgets."
   - **See:** `uv run python -m scripts.cache_demo --rename "Renamed in the lesson"` prints `PATCH task 4: 200` on a fresh database, then the list and the task as `miss` with the new title, then `hit`; `docker compose exec redis redis-cli get tasks:1:version` went up by one. `uv run pytest tests/test_task_cache_routes.py --no-cov -q` goes from `7 failed, 4 passed` (before the conftest edit) to `11 passed`: per user, per write, after the commit, errors never cached.
13. The limiter's counters in Redis (16 lines).
   - **Type:** first `uv run pytest tests/unit/test_redis_store.py tests/test_rate_limit_store_down.py --no-cov -q`: `9 failed, 3 passed`. Then in `app/core/rate_limit.py`: the Lua script in place of `COUNT_AND_EXPIRE = ""`: `local count = redis.call('INCR', KEYS[1])`, `if redis.call('TTL', KEYS[1]) < 0 then`, the `EXPIRE` call, `end`, `return count`, inside triple quotes; the body of `RedisStore.hit`: `if failed_in_this_request():` raising `StoreUnavailable`, `try:` returning `int(await self.count_and_expire(keys=[self.PREFIX + key], args=[window_seconds]))`, `except REDIS_FAILURES as error:`, `mark_failed()` and `raise StoreUnavailable from error`. Then in `lifespan`, above `yield`: `app.state.rate_limit_store = await choose_store(redis)` with its comment, and the comment of the `InMemoryStore()` line in `create_app` (save each).
   - **Say:** "count and expire, together."
   - **See:** `uv run pytest tests/unit/test_redis_store.py --no-cov -q` prints `9 passed`; after the server reloads, `uv run python -m scripts.cache_demo` prints `remaining:` counting down from 98, `docker compose exec redis redis-cli --scan --pattern "ratelimit:*"` lists `ratelimit:api:1`, and after a save that makes `--reload` restart the server the next run carries on (93, 92) instead of starting again at 98.
14. Open or closed (14 lines).
   - **Type:** in `app/core/rate_limit.py`: the `store_down: Literal["open", "closed"]` parameter of `count_request`; around `count = await store.hit(key, window_seconds)` a `try:` and `except StoreUnavailable:` with `if store_down == "closed":` raising `ServiceUnavailableError("Rate limiting is unavailable. Try again shortly.") from None`, then `logger.warning("The %s limit is not applied: its store is unavailable", name)` and `return`; the parameter `store_down: Literal["open", "closed"] = "open"` of `rate_limit`, and `store_down` as the last argument of the two `count_request` calls; in `app/api/v1/auth.py` the argument `store_down="closed",` of the login limiter (save each).
   - **Say:** "open, or closed."
   - **See:** `uv run pytest tests/test_rate_limit_store_down.py --no-cov -q` goes from `2 failed, 1 passed` to `3 passed`, and `uv run pytest -q` ends with `240 passed` and coverage 98%: no starter test is red any more.
15. The `api` service waits for Redis (3 lines).
   - **Type:** stop the server in the first terminal (Ctrl+C). In `compose.yaml`, in the `api` service: under `depends_on:` after `notify:` the key `redis:` with `condition: service_healthy`, and under `environment:` after `NOTIFY_BASE_URL` the line `REDIS_URL: redis://redis:6379/0` (save).
   - **Say:** "the api waits for redis."
   - **See:** `docker compose up -d --build --wait` ends with `api-1 Healthy`; `docker compose logs --no-log-prefix --tail 3 api` shows JSON lines (uvicorn's start-up lines and access lines with `"user_id": 1` after a request); `uv run python -m scripts.cache_demo` works against the container, and after `docker compose restart api` the next run's `remaining:` carries on (95 became 93 in the preparing run) because the counters live in Redis.
16. Redis stopped, in the container (0 lines).
   - **Type:** `docker compose stop redis`.
   - **Say:** "stop it, it still answers."
   - **See:** `uv run python -m scripts.cache_demo` still prints four lines with `X-Cache: miss` and `remaining: -` (the API limiter fails open and the cache steps aside; the server's log has one `WARNING` per request); `uv run python -m scripts.cache_demo --user bob@example.com` stops with `sign-in answered 503` (the login limiter fails closed); `uv run python -m scripts.probe api/v1/health/ready` prints `503 Service Unavailable` naming `redis` while `api/v1/health` is still `{"status":"ok"}`. `docker compose start redis` and it recovers; the cache and the counters start empty, because Redis keeps nothing.

## Break it on purpose

- A cache key without the user. In `key_for`, change the last line to `return f"tasks:{digest}"` (1 line). `docker compose up -d --build --wait api`, then `docker compose exec redis redis-cli flushall`, then `uv run python -m scripts.cache_demo --user alice@example.com` and `uv run python -m scripts.cache_demo --user bob@example.com`. Say: "whose page is this?"
  - **See:** Bob's first line is `X-Cache: hit` and lists Alice's titles (`Plan the next sprint`, `Renamed in the lesson`, ...), and Bob's `task` lines show Alice's task: a hit nobody should get. Undo the edit (Ctrl+Z), `docker compose up -d --build --wait api`, `flushall` again: Bob's list is a `miss` with his own tasks.
- Forget the invalidation. Delete the line `dependencies=[InvalidatesTasks],` from `update_task` (no typing). `docker compose up -d --build --wait api`, `flushall`, `uv run python -m scripts.cache_demo --user alice@example.com`, then `uv run python -m scripts.cache_demo --rename "Stale on purpose"`. Say: "the write said 200."
  - **See:** `PATCH task 5: 200`, and yet the list and the task are `hit` with the old title, until the 60 seconds of the TTL pass; the unit test `test_every_write_forgets_the_users_cached_pages` would have said so at once. Undo the edit (Ctrl+Z), rebuild: the next rename is followed by `miss`.
- Before and after, with numbers. Follow `loadtest/README.md` from the lab folder: `docker compose --env-file .env --env-file loadtest/loadtest.env --env-file loadtest/cache-off.env up -d --wait api`, `docker compose run --rm --no-deps loadtest`, then `docker compose --env-file .env --env-file loadtest/loadtest.env up -d --wait api` and the same `run`; at the end `docker compose up -d --wait api` puts the defaults back. Say: "read the numbers aloud."
  - **See:** the load test raises `RATE_LIMIT_API` through `loadtest.env`, because the API's own limit (100 a minute per user) would answer 429; say so. In the preparing run, cache off: 234 and 227 requests a second, 85 and 88 ms on average, 113 and 118 ms at the 95th percentile, `cache_hits` 0%; cache on: 402 and 401 requests a second, 49 and 50 ms, 60 and 61 ms, `cache_hits` 99.97% and 100%. Read yours: about 1.7 times the throughput. Say what is left in a hit: the token check, one database row, the limiter's Redis call and 24 kB of JSON.

## Recap and next lesson

- See first: structured JSON logs, a request id on the response and the lines, metrics by route template, readiness next to liveness.
- A cache is a key and a rule: user, version, path and query; bump the version after the commit; never cache an error.
- Redis is a dependency like any other: the cache steps aside, the API limiter fails open, the login limiter fails closed, and the counters outlive a restart.
- Next: lesson 20, final validation: the whole system once more, from a clean clone, against everything the course promised.

## Timing

- Opening: 2 min
- Concepts: 5 min
- Lab walkthrough: 19 min
- Break it on purpose: 5 min
- Recap and next lesson: 2 min
