# REST API Mastery with FastAPI

[![Checks](https://github.com/Donetello/rest-api-mastery-fastapi/actions/workflows/checks.yml/badge.svg?branch=build/course-labs)](https://github.com/Donetello/rest-api-mastery-fastapi/actions/workflows/checks.yml)

This is the instructor repository for a 20-lesson video course on building REST
APIs with FastAPI. Each lesson has a working lab folder that builds on the one
before it, ending in a complete Task Management API, and an instructor run-sheet
that guides the recording of that lesson. Every lab is started and exercised by
automated checks on every push.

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

## Adjusting the course

The split of topics across the 20 labs is adjustable to your course content:
labs can be merged, split or reordered, and each lab folder is a complete,
working copy, so a change stays local to the lessons it touches.

Design choices and their alternatives are listed in [docs/decisions.md](docs/decisions.md).
