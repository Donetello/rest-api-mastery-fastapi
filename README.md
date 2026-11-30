# REST API Mastery with FastAPI

[![Checks](https://github.com/Donetello/rest-api-mastery-fastapi/actions/workflows/checks.yml/badge.svg)](https://github.com/Donetello/rest-api-mastery-fastapi/actions/workflows/checks.yml)

## What this is

The working material for a 20-lesson video course on building REST APIs with FastAPI. Every lesson has a lab folder
(`labs/`) that builds on the one before it and ends in a complete Task Management API, and an instructor run-sheet
(`instructor/`) that guides the recording of that lesson. The repository holds the code, the run-sheets, and the decisions record and client walkthrough under `docs/`; there are no slides or student handouts.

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

Compose publishes four ports on loopback: 8000 (`API_PORT`), 5432 (`DB_PORT`), 6379 (`REDIS_PORT`) and 8100 (`NOTIFY_PORT`). If one is
taken, copy `.env.example` to `.env` in that folder and change that variable first.
To stop and delete everything again: `docker compose down -v`.

`python scripts/validate.py` in the same folder checks the whole stack without a click (seven stages, one `PASS` or `FAIL` line
each; it needs Docker and [uv](https://docs.astral.sh/uv/)). [docs/client-walkthrough.md](docs/client-walkthrough.md) is a
ten-minute order of play for looking through the repository.

## How a lesson is recorded

Each run-sheet in `instructor/` has the same sections: outcome, before recording, opening, concepts, a lab walkthrough, break it
on purpose, recap, and timing. The run-sheets are prompts and key phrases, not scripts to read aloud. The target length of each video is 25 to 35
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
| 7 | PostgreSQL and SQLAlchemy | [lab-07-postgres-sqlalchemy](labs/lab-07-postgres-sqlalchemy) | [lesson-07](instructor/lesson-07.md) | PostgreSQL in Docker Compose and async SQLAlchemy: tasks are stored in a table and survive restarts; create, list and read work, update and delete wait for lab 8. |
| 8 | CRUD operations and transaction management | [lab-08-crud-transactions](labs/lab-08-crud-transactions) | [lesson-08](instructor/lesson-08.md) | Full task CRUD on PostgreSQL: `PUT` replaces, `PATCH` changes what was sent, `DELETE` returns 204, and each request is one transaction that commits or rolls back. |
| 9 | Relational data modelling and database migrations | [lab-09-relations-migrations](labs/lab-09-relations-migrations) | [lesson-09](instructor/lesson-09.md) | Users own tasks: a `users` table with a cascading foreign key and unique e-mails, and Alembic migrations with a seed script replace `create_all`. |
| 10 | API error handling and exception management | [lab-10-error-handling](labs/lab-10-error-handling) | [lesson-10](instructor/lesson-10.md) | Every error becomes an RFC 9457 problem document (`application/problem+json`): one handler per kind of failure, validation errors list their fields, and a 500 shows nothing internal. |
| 11 | Authentication with OAuth 2.0 and JWT | [lab-11-authentication-jwt](labs/lab-11-authentication-jwt) | [lesson-11](instructor/lesson-11.md) | Register and log in with the OAuth 2.0 password flow: Argon2 hashes, 15-minute JWT access tokens, rotating refresh tokens that revoke the session when replayed, and logout. |
| 12 | Authorization and access control | [lab-12-authorization](labs/lab-12-authorization) | [lesson-12](instructor/lesson-12.md) | Every task query is scoped to its owner (another user's task is a 404), `owner_id` and `role` never come from a body, plus an admin-only route. |
| 13 | Pagination, filtering, sorting and rate limiting | [lab-13-pagination-filtering-rate-limiting](labs/lab-13-pagination-filtering-rate-limiting) | [lesson-13](instructor/lesson-13.md) | `GET /tasks` becomes a page with filters, a whitelisted sort and supporting indexes, and a hand-written rate limiter answers 429 with `Retry-After` for logins and task calls. |
| 14 | Background processing and asynchronous tasks | [lab-14-background-tasks](labs/lab-14-background-tasks) | [lesson-14](instructor/lesson-14.md) | FastAPI `BackgroundTasks` send a welcome e-mail after registration and run CSV task exports behind a 202 and a status route. |
| 15 | Automated API testing with pytest | [lab-15-testing-pytest](labs/lab-15-testing-pytest) | [lesson-15](instructor/lesson-15.md) | The API's own pytest suite: in-process `httpx` calls, a separate test database, one rolled-back transaction per test, three signed-in clients, and a coverage floor of 85%. |
| 16 | API documentation and OpenAPI | [lab-16-openapi-docs](labs/lab-16-openapi-docs) | [lesson-16](instructor/lesson-16.md) | The generated OpenAPI document made good: summaries, examples, documented problem responses, an exported `openapi.json` and a strict check against the lab 3 contract. |
| 17 | External API integration and API management | [lab-17-external-api-integration](labs/lab-17-external-api-integration) | [lesson-17](instructor/lesson-17.md) | The API calls a stand-in notification service with timeouts, retries and a logged fallback, so an outage never fails a request; plus exact-origin CORS. |
| 18 | Docker, CI/CD and cloud deployment | [lab-18-docker-cicd-deploy](labs/lab-18-docker-cicd-deploy) | [lesson-18](instructor/lesson-18.md) | The whole stack in containers: a multi-stage non-root `Dockerfile`, an `api` service in Compose, a GitHub Actions workflow and a Render Blueprint; nothing is deployed by the lab. |
| 19 | Performance, caching and observability | [lab-19-caching-observability](labs/lab-19-caching-observability) | [lesson-19](instructor/lesson-19.md) | Redis caching of task reads with `X-Cache` headers, a Redis-backed rate limiter, request ids, JSON logs, Prometheus metrics, a readiness route and a k6 load test. |
| 20 | Complete and validate | [lab-20-complete-and-validate](labs/lab-20-complete-and-validate) | [lesson-20](instructor/lesson-20.md) | The finished API proven without a click: one `docker compose up` starts it, `scripts/validate.py` runs seven stages, and a security checklist maps OWASP risks to tests. |

## Checks

Every push runs the Checks workflow (the badge at the top): one job for repository-wide checks (run-sheet structure, the
typing budget, the front page's links, no `.env` files tracked) and one job for each of the 20 labs, which starts that lab as its README says
and exercises it. Locally, from the repository root: `uv run --project checks pytest checks -v` (about 20 minutes; needs Docker and uv).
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
