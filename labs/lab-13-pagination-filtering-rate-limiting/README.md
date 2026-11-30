# Lab 13: pagination, filtering, sorting and rate limiting

Until now `GET /tasks` returned every task of the caller in one answer, and nothing in the API
was rate limited: a user with 200 000 tasks could take the server down with one request, and
login could be tried as often as an attacker liked. This lab turns the list into a page and puts
a limit on login and on the task routes.

Docker Desktop (or Docker Engine with the Compose plugin) must be running.

## What it adds

| File | Purpose |
|---|---|
| `app/schemas/common.py` | `Page[T]` (`items`, `total`, `limit`, `offset`), `TaskPage` (the contract's name for a page of tasks) and `TaskQuery`, the query string of `GET /tasks` |
| `app/repositories/tasks.py` | `TaskRepository.list(query)` returns `(tasks, total)`: filters, a whitelisted sort, `LIMIT`/`OFFSET`, always for one owner |
| `app/api/v1/tasks.py` | `GET /api/v1/tasks` answers with a `TaskPage`; the task routes are rate limited per user |
| `app/core/rate_limit.py` | `rate_limit(name, limit, window_seconds, key)` dependency, the `RateLimitStore` protocol and `InMemoryStore` |
| `app/api/v1/auth.py` | `POST /auth/login` is rate limited per IP address |
| `app/core/errors.py` | `RateLimitedError` can carry extra headers (the `X-RateLimit-*` ones) |
| `app/main.py` | one `InMemoryStore` per application, in `app.state.rate_limit_store` |
| `app/config.py` | `RATE_LIMIT_LOGIN` (5), `RATE_LIMIT_API` (100), `RATE_LIMIT_WINDOW_SECONDS` (60) |
| `app/models/task.py`, `migrations/versions/0005_task_indexes.py` | indexes on `(owner_id, status)` and `(owner_id, due_date)` |
| `app/seed.py` | `python -m app.seed --bulk 50000`: one extra user with that many tasks, for timing |

## How it works

- **A page, not a list.** `GET /api/v1/tasks` returns `{"items": [...], "total": 57, "limit": 20, "offset": 0}`.
  `total` is how many tasks match the filters for this user, whatever `limit` and `offset` are; the count and the page
  are read in the same transaction.
- **Query parameters** (the names, limits and defaults come from the lab 3 contract):

  | Parameter | Meaning |
  |---|---|
  | `limit` | page size, 1 to 100, default 20 |
  | `offset` | how many tasks to skip, default 0 (the contract sets no maximum; here it stops at 2 147 483 647, the largest integer the database takes, so a huge value is a 422 and not a 500) |
  | `status`, `priority` | only tasks with this status / priority |
  | `due_before`, `due_after` | due on or before / on or after this date (inclusive); a task without a due date matches neither |
  | `sort` | `created_at`, `due_date`, `priority`, `title`, each with an optional `-` in front for descending; default `-created_at` (newest first) |

  `TaskQuery` is a Pydantic model (`Annotated[TaskQuery, Query()]` in the route) with `extra="forbid"`, so a parameter
  it does not list (`?page=2`) is a 422 problem document, and so is every value outside the table.
- **Sorting never touches SQL text.** `sort` can only be one of the eight listed values (the OpenAPI document lists them).
  The repository looks the field up in a fixed dictionary of columns (`SORT_COLUMNS`) and the `-` only chooses
  `.desc()` or `.asc()`. `priority` sorts by a SQL `CASE` (low, medium, high), not A to Z. A task without a due date
  sorts last in both directions. Every ordering ends with the task id, so two tasks with the same value never swap
  places between pages.
- **Rate limiting is a fixed-window counter.** The first request of a key opens a window of
  `RATE_LIMIT_WINDOW_SECONDS` seconds; requests in that window are counted, the one after the limit is answered with
  `429` and a problem document, and the next request after the window ends starts a new window.
  - `POST /auth/login`: 5 attempts per window per IP address, counting every attempt, right password or wrong. The
    address is the connection's; the application never reads `X-Forwarded-For`.
  - Every `/tasks` route: 100 requests per window per signed-in user. Without a valid token the answer is 401 and
    nothing is counted.
  - A limited route sends `X-RateLimit-Limit` and `X-RateLimit-Remaining` on every answer, the `429` included; the
    `429` also sends `Retry-After`, the seconds until the window ends (at least 1).
- **The store is one object per application** (`app.state.rate_limit_store`), reached through the `get_store`
  dependency. `InMemoryStore` forgets expired windows (it sweeps every 30 seconds), so it does not grow with every client it
  ever saw. It counts per process: a restart, or a second worker, starts from zero. Lab 19 puts Redis behind the same
  `RateLimitStore` protocol (`hit`, `ttl`).
- **Offset paging** reads and throws away the first `offset` rows, so a deep page is slow, and a task added while someone
  pages through can shift every later page. The alternative, keyset ("cursor") paging, asks for "the next 20 after
  this one" and does not have that cost; lesson 13 explains it, this lab does not build it.
- **The two indexes** serve `WHERE owner_id = ? AND status = ?` and `WHERE owner_id = ? AND due_date <= ?`. The
  single-column index on `owner_id` from lab 7 is now a prefix of both and could be dropped; it is left in place.

## Start the server with `--no-proxy-headers`

By default uvicorn trusts `127.0.0.1` as a proxy and replaces the address of a connection with whatever
`X-Forwarded-For` says. Every request you send from your own machine comes from `127.0.0.1`, so with the
default start command `curl -H "X-Forwarded-For: 1.2.3.4"` pretends to be a new client on every call and the
per-IP login limit stops nothing. This lab therefore always starts uvicorn with `--no-proxy-headers`
(`lab.toml`, which the check uses, says the same). Behind a real proxy you do the opposite and list the proxy's
address with `--forwarded-allow-ips` instead; that is lab 18.

## Start it

From this folder, copy the settings file (PowerShell: `Copy-Item .env.example .env`;
bash or zsh: `cp .env.example .env`). Then start the database and wait until it is healthy:

```
docker compose up -d --wait db
```

create the tables, fill in the demo data:

```
uv run alembic upgrade head
uv run python -m app.seed
```

then start the API:

```
uv run uvicorn app.main:app --reload --no-proxy-headers
```

Coming from lab 12 with data you want to keep: copy this folder over your lab 12 folder and run
`uv run alembic upgrade head`.

Without uv, use a virtual environment and pip instead (once):

```
python -m venv .venv
```

Activate it (PowerShell: `.venv\Scripts\Activate.ps1`; bash or zsh: `source .venv/bin/activate`), then:

```
pip install -r requirements.txt
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --no-proxy-headers
```

If port 5432 is already used on your machine, put `DB_PORT=5433` in `.env` before starting;
both `docker compose` and the API read it.

## See it working

Open <http://127.0.0.1:8000/docs>. The seed users all have the password `Password123!`.

- Click **Authorize** as `alice@example.com`. `GET /api/v1/tasks` is a page: `total` 5, `limit` 20, `offset` 0, the
  newest task first.
- Try `limit` 2 and `offset` 2, then `status` `todo`, `priority` `high`, `due_after` and `due_before`, and the
  `sort` drop-down (it lists the eight values). `sort` `priority` gives low, medium, high; `-priority` the reverse.
- `limit` 0, `limit` 101, `offset` -1 and an unknown parameter such as `?page=2` are all 422 problems.
- `POST /api/v1/auth/login` six times in a minute (a wrong password counts too): the sixth is `429` with `Retry-After`.
  Wait that many seconds and it works again. Look at the response headers of any call to `/tasks`: `X-RateLimit-Limit`
  and `X-RateLimit-Remaining`.

With curl (`curl.exe` in PowerShell): log in with `curl -X POST http://127.0.0.1:8000/api/v1/auth/login -d "username=alice@example.com&password=Password123!"`, then
`curl -i "http://127.0.0.1:8000/api/v1/tasks?limit=2&sort=priority" -H "Authorization: Bearer <access_token>"`.

### Fifty thousand tasks

```
uv run python -m app.seed --bulk 50000
```

adds `bulk@example.com` (password `Password123!`) with 50 000 tasks, in batches of 5 000. Run it again and nothing is
duplicated. Log in as that user and compare `GET /api/v1/tasks` (20 rows, `total` 50000) with
`GET /api/v1/tasks?limit=100&offset=49900` (the same query, a deep page). It uses the `Bulk task ` title prefix as its
marker, so the three demo users are never touched.

To run the check, from the repository root (it starts its own databases on free ports and removes everything afterwards;
it needs about three minutes, because it starts the lab five times to try different limits):

```
uv run --project checks pytest checks/test_lab_13.py -v
```

## Reset

Stop the server with Ctrl+C. To stop the database and keep the data: `docker compose down`.
To stop it and delete all stored data, then build the tables and the demo data again:

```
docker compose down -v
docker compose up -d --wait db
uv run alembic upgrade head
uv run python -m app.seed
```

If you tried the limit and are locked out, wait for `Retry-After` seconds, or restart the server: the counters live in
its memory.

## starter/

| File | What it is |
|---|---|
| `starter/app/seed.py` | the `--bulk N` option of the seed: lab 12's seed plus `seed_bulk` and the argument parsing. Without the option it behaves exactly as before; the instructor uses it to show the problem before the lab and again in "Break it" |
| `starter/app/schemas/common.py` | `TaskSort` (the eight sort values), `Page[T]` and `TaskPage`. Nothing uses them until the lab's later steps; `TaskQuery` is typed live |
| `starter/owasp-api-top10.md` | the OWASP table with API2, API4 and API6 brought up to date, a document the instructor walks through at the end, not code |
