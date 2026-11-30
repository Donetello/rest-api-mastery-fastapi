# REST API Mastery with FastAPI

[![Checks](https://github.com/Donetello/rest-api-mastery-fastapi/actions/workflows/checks.yml/badge.svg?branch=build/course-labs)](https://github.com/Donetello/rest-api-mastery-fastapi/actions/workflows/checks.yml)

## What this is

The working material for a 20-lesson video course on building REST APIs with FastAPI. Every lesson has a lab folder
(`labs/`) that builds on the one before it and ends in a complete Task Management API, and an instructor run-sheet
(`instructor/`) that guides the recording of that lesson. The repository holds code and run-sheets only.

## See the finished API in one command

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine with the Compose plugin), running.
From the repository root:

```
cd labs/lab-20-complete-and-validate
docker compose up -d --build --wait
```

This builds the image, starts PostgreSQL, Redis and a small stand-in notification service, applies the database migrations,
loads demo data and returns when everything is healthy. Then open the interactive API documentation:

**http://127.0.0.1:8000/docs**

Use the lock icon (Authorize) and sign in as the demo user. All accounts are demo data with a public, fake password and exist
only on your machine:

| Field | Value |
|---|---|
| `username` | `alice@example.com` |
| `password` | `Password123!` |

If port 8000 or 5432 is taken, copy `.env.example` to `.env` in that folder and change `API_PORT` or `DB_PORT` first.
To stop and delete everything again: `docker compose down -v`.

`python scripts/validate.py` in the same folder checks the whole stack without a click (seven stages, one `PASS` or `FAIL` line
each; it needs Docker and [uv](https://docs.astral.sh/uv/)). [docs/client-walkthrough.md](docs/client-walkthrough.md) is a
ten-minute order of play for looking through the repository.

## How a lesson is recorded

Each run-sheet in `instructor/` has the same sections: outcome, before recording, opening, concepts, a lab walkthrough, break it
on purpose, recap, and timing. The run-sheets are prompts and key phrases, not scripts to read aloud. A lesson runs 25 to 35
minutes: about 8 to 10 concepts, 15 to 20 minutes of live lab, and a 2-minute recap. In the lab part the instructor starts from
the previous lab's folder and types the new code live, one step at a time, and every step ends with something visible (a page, a
response, a test result). The "break it on purpose" items are failures the instructor causes deliberately and then fixes, such as a
forgotten commit or a replayed refresh token. `instructor/recording-checklist.md` lists the setup for each recording.

**Starter files.** Some labs have a `starter/` folder. A lesson that is 25 to 35 minutes long cannot type everything, so the
instructor types at most 160 lines per lesson live (a check enforces it) and copies the rest in from `starter/`: boilerplate that
does not change what the student sees, such as imports, a model's columns, a test fixture or a Postman collection. The ideas a
lesson teaches are never in `starter/`; they are typed on camera. Each lab's README says what its `starter/` holds.

## Course map

| # | Lesson | Lab folder | Run-sheet | What gets built |
|---|---|---|---|---|
| 1 | REST fundamentals | [lab-01-rest-fundamentals](labs/lab-01-rest-fundamentals) | [lesson-01](instructor/lesson-01.md) | A standard-library bookstore API to judge against REST and the Richardson levels |
| 2 | HTTP | [lab-02-http](labs/lab-02-http) | [lesson-02](instructor/lesson-02.md) | A standard-library notes API that shows status codes, headers, content negotiation, ETags and HEAD |
| 3 | Contract design | [lab-03-contract-design](labs/lab-03-contract-design) | [lesson-03](instructor/lesson-03.md) | The OpenAPI 3.1 contract for the Task Management API, with design notes, that every later lab is checked against |
| 4 | FastAPI application architecture | [lab-04-app-architecture](labs/lab-04-app-architecture) | [lesson-04](instructor/lesson-04.md) | The first FastAPI app: app factory, settings from the environment, a versioned router with a health check and two dummy tasks |
| 5 | Request handling and async | [lab-05-request-handling-async](labs/lab-05-request-handling-async) | [lesson-05](instructor/lesson-05.md) | In-memory task CRUD with path, query and header parameters and a dependency, plus a stopwatch demo of `async def`, threads and blocking calls |
| 6 | Data validation and serialisation with Pydantic | [lab-06-pydantic-validation](labs/lab-06-pydantic-validation) | [lesson-06](instructor/lesson-06.md) | Pydantic models for create, replace, patch and read: validated input, filtered responses, enums, custom validators and `PATCH` with `exclude_unset` |
| 7 | PostgreSQL and SQLAlchemy | [lab-07-postgres-sqlalchemy](labs/lab-07-postgres-sqlalchemy) | [lesson-07](instructor/lesson-07.md) | PostgreSQL in Docker Compose and async SQLAlchemy: tasks are stored in a table, so `POST /tasks`, `GET /tasks` and `GET /tasks/{id}` survive restarts; `PUT`, `PATCH` and `DELETE` wait for lab 8 |
| 8 | CRUD operations and transaction management | [lab-08-crud-transactions](labs/lab-08-crud-transactions) | [lesson-08](instructor/lesson-08.md) | Full task CRUD on PostgreSQL: `PUT` replaces, `PATCH` changes only what was sent, `DELETE` returns 204; a repository holds the SQL and one transaction per request commits or rolls back, shown with an all-or-nothing bulk insert |
| 9 | Relational data modelling and database migrations | [lab-09-relations-migrations](labs/lab-09-relations-migrations) | [lesson-09](instructor/lesson-09.md) | Users own tasks: a `users` table, a foreign key with cascade, unique lower-cased emails (409), unknown owners (422) and a server-set `completed_at`; Alembic migrations replace `create_all`, with a seed script |
| 10 | API error handling and exception management | [lab-10-error-handling](labs/lab-10-error-handling) | [lesson-10](instructor/lesson-10.md) | Every error is an RFC 9457 problem document (`application/problem+json`): `AppError` classes, one handler per kind of failure (our errors, unknown routes and wrong methods, validation with a field list, database and unexpected errors), a generic 500 that logs the real exception |
| 11 | Authentication with OAuth 2.0 and JWT | [lab-11-authentication-jwt](labs/lab-11-authentication-jwt) | [lesson-11](instructor/lesson-11.md) | Register and log in (OAuth 2.0 password flow, so Swagger's Authorize works): Argon2 password hashes, 15-minute HS256 access tokens, opaque refresh tokens stored as hashes that rotate on every use and revoke the whole session when replayed, logout, and every task route behind `get_current_user` (owner scoping waits for lab 12) |
| 12 | Authorization and access control | [lab-12-authorization](labs/lab-12-authorization) | [lesson-12](instructor/lesson-12.md) | Every task query is scoped to its owner in the data layer (another user's task is a 404, the same as a missing one), `owner_id` and `role` are never accepted from a request body, an admin role with a 403-protected `GET /admin/users`, and the OWASP API Security Top 10 (2023) mapped to this API |
| 13 | Pagination, filtering, sorting and rate limiting | [lab-13-pagination-filtering-rate-limiting](labs/lab-13-pagination-filtering-rate-limiting) | [lesson-13](instructor/lesson-13.md) | `GET /tasks` is a page (`items`, `total`, `limit`, `offset`) with `status`, `priority`, `due_before` and `due_after` filters and a whitelisted `sort` (never a request string in SQL), validated by a Pydantic query model; indexes on `(owner_id, status)` and `(owner_id, due_date)`; a hand-written fixed-window rate limiter (login per IP address, `/tasks` per user) answering 429 with `Retry-After` and `X-RateLimit-*` headers; `python -m app.seed --bulk 50000` |
| 14 | Background processing and asynchronous tasks | [lab-14-background-tasks](labs/lab-14-background-tasks) | [lesson-14](instructor/lesson-14.md) | FastAPI `BackgroundTasks`: registration sends a welcome e-mail after the response (an `EmailSender` protocol and a file-based outbox), and `POST /tasks/exports` answers 202 with a `Location` header while a background function writes the caller's tasks to a CSV file (`pending`, `running`, `done` or `failed`, polled at `GET /tasks/exports/{id}`, downloaded at `.../download`, 409 until done); exports are owner-scoped, the background function opens its own database session, and the run-sheet shows where in-process background tasks stop being enough |
| 15 | Automated API testing with pytest | [lab-15-testing-pytest](labs/lab-15-testing-pytest) | [lesson-15](instructor/lesson-15.md) | The API's own pytest suite (`tests/`, 134 tests): `httpx.AsyncClient` over `ASGITransport` calls the app in-process, a separate `taskapi_test` database (created by a compose init script, or by the suite itself; the suite refuses any name not ending in `_test`) is migrated once per run, and every test runs in an outer transaction with a savepoint session that is rolled back, so tests share nothing and pass under `pytest-randomly` in any order; `get_session`, the e-mail sender, the rate-limit store and the export's session factory are swapped per test, and `auth_client`, `other_client` and `admin_client` let one test act as several users; covers every endpoint's success and 401/403/404/409/422/429 paths, ownership, refresh rotation and reuse, pagination, filters and the stable sort tie-break, the export lifecycle, problem documents, and unit tests for `security.py` and the rate-limit store with an injected clock; `--cov-fail-under=85` is configured (about 98% reached) |
| 16 | API documentation and OpenAPI | [lab-16-openapi-docs](labs/lab-16-openapi-docs) | [lesson-16](instructor/lesson-16.md) | The generated OpenAPI document made good and checked against the lab 3 contract: an app front page (title, version `1.1.0`, description, contact, tags with descriptions), a written summary and a camelCase `operationId` on every operation, every error status documented as an RFC 9457 `Problem` with media type `application/problem+json` (`PROBLEM_RESPONSES`, the default `HTTPValidationError` never appears), examples on every schema, a deterministic `python -m scripts.export_openapi` that writes the committed `openapi.json` without a database or server, a strict `python -m scripts.contract_check contract/openapi.yaml openapi.json` (operations, success and error statuses in both directions, schema property names; `contract/pending.txt` lists the promised `GET /health/ready` until lab 19 builds it; `contract/openapi.yaml` is the lab 3 contract amended to version 1.1.0 with the 429 and 422 responses it forgot, see `contract/CHANGELOG.md`), `GET /health` trimmed to the contract's `HealthStatus`, and a Postman collection and environment generated from `openapi.json` by `scripts/make_postman.py`; 142 tests, coverage about 98% |
| 17 | External API integration and API management | [lab-17-external-api-integration](labs/lab-17-external-api-integration) | [lesson-17](instructor/lesson-17.md) | The API calls another service and survives it: a stand-in notification service in its own container (`notification_service/`, Compose service `notify` on `NOTIFY_PORT`, with a `/_control` endpoint that makes it fail or answer slowly) is told when a task becomes `done`, from a background task after the commit; `NotificationClient` on one shared `httpx.AsyncClient` from the lifespan has explicit timeouts (a 2 s cap per attempt), three attempts with 0.2 s and 0.4 s pauses, retries only timeouts, connection errors and `5xx` (never a `4xx`) and falls back to logging, so a dead or slow service never slows or fails the `PATCH`; the unit tests mock it with `respx`; CORS only for exactly configured origins (`CORS_ORIGINS`, comma-separated); `docs/api-versioning.md` covers URL versioning, breaking changes, `Deprecation` and `Sunset` headers and what an API gateway adds; `openapi.json` and the contract check are unchanged; 171 tests, coverage about 98% |
| 18 | Docker, CI/CD and cloud deployment | [lab-18-docker-cicd-deploy](labs/lab-18-docker-cicd-deploy) | [lesson-18](instructor/lesson-18.md) | The whole stack in containers: a multi-stage `Dockerfile` (uv installs the locked, non-dev dependencies into a virtual environment; the final image holds only that and the application, runs as a non-root user and checks its own health), an allow-list `.dockerignore`, `scripts/start.sh` (migrate, then start uvicorn), and an `api` service in Compose so `docker compose up -d --build --wait` brings up the API, database and notification stand-in with migrations applied (the host-run way of the earlier labs still works); a GitHub Actions workflow for a student's own repository (`lint`, `test` with a Postgres service container, and `build`, which pushes to `ghcr.io` only from `main`); a Render Blueprint (`render.yaml`) and a deployment guide, where a `postgres://` database URL now gets the asyncpg driver; nothing is deployed or published by the lab; 174 tests, coverage about 98% |
| 19 | Performance, caching and observability | [lab-19-caching-observability](labs/lab-19-caching-observability) | [lesson-19](instructor/lesson-19.md) | Redis in the Compose stack: the two task reads are cached per user (`X-Cache: hit` or `miss`) under a versioned key that every write bumps after its commit, the rate limiter keeps its counters in Redis (a Lua script) and survives an API restart, and a Redis outage never breaks the API (the cache steps aside, the API limiter fails open, the login limiter fails closed); observability: a request id on every response and log line, JSON logs that never hold bodies, `Authorization`, `Cookie` or query strings, Prometheus metrics at `GET /metrics` labelled by route template, and `GET /api/v1/health/ready` naming the dependency that is down beside the unchanged liveness route (the contract's last pending operation, so `contract/pending.txt` is empty); a k6 load test that runs from Docker and measures the cache; 240 tests (the new ones use a real Redis, database 15), coverage about 98% |
| 20 | Complete and validate | [lab-20-complete-and-validate](labs/lab-20-complete-and-validate) | [lesson-20](instructor/lesson-20.md) | The finished API proven without a click: `docker compose up -d --build --wait` is the whole start (the container seeds the demo users when Compose says so, never otherwise), and `python scripts/validate.py` runs seven stages, one `PASS` or `FAIL` line each, and removes everything it started: the stack comes up healthy, the seed signs Alice in, the lab's 275 tests pass (coverage about 98%), the live container's `/openapi.json` keeps the contract (`contract/pending.txt` is empty), a Newman collection in Docker passes (77 assertions over the whole journey and the cases that must be refused: no token, another user's task, an invalid body, a bad or logged-out refresh token), and ruff is clean; `SECURITY-CHECKLIST.md` gives each OWASP API Top 10 (2023) risk the code that closes it and a test that exists; the final README starts, tests, validates, load tests and points to deployment |

## Checks

Every push runs the Checks workflow (the badge at the top): one job for repository-wide checks (run-sheet structure, the
typing budget, the front page's links, no `.env` files tracked) and one job for each of the 20 labs, which starts that lab as its README says
and exercises it. Locally, from the repository root: `uv run --project checks pytest checks -v` (about 8 minutes, needs Docker).
Test counts quoted in the course map and in the run-sheets are what was observed when they were written and will drift if code changes.

## Adjusting the course

The split of topics across the 20 labs is adjustable to your course content: labs can be merged, split or reordered, and each
lab folder is a complete, working copy, so a change stays local to the lessons it touches.

## Decisions

Design choices and their alternatives (15 of them, with the pick and what happened during the build) are in
[docs/decisions.md](docs/decisions.md).

## Not included

- No slides and no student handouts: the course material is the code and the run-sheets.
- No real data and no real secrets: all users, tasks and e-mail addresses are dummy data, and every key and password in the
  repository is an obviously fake value for local use.
- Nothing is deployed or published by the labs: the Docker, pipeline and Render files in lab 18 and later are ready to use,
  but nothing has been pushed to a registry or a hosting account.
