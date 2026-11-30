# Lab 10: API error handling and exception management

Lab 9 answered errors in several different ways: FastAPI's default `{"detail": "..."}`
for an unknown task, a different body for a validation error, another for an unknown
route, hand-written messages for a duplicate email. A client cannot write one piece of
code that understands them all. This lab gives the API one error format, the
[RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) "problem details" document, served as
`application/problem+json`, and makes sure nothing internal ever leaks into it.

Docker Desktop (or Docker Engine with the Compose plugin) must be running.

## What every error looks like

```json
{
  "type": "https://taskapi.example/problems/not-found",
  "title": "Not Found",
  "status": 404,
  "detail": "Task not found",
  "instance": "/api/v1/tasks/999999"
}
```

- `type` names the kind of problem (a stable address that does not need to exist as a page), `title` is the standard HTTP reason phrase, `status` repeats the HTTP status, `detail` explains this one occurrence and `instance` is the path of the request that failed.
- A validation error (422) adds `errors`, one entry per bad field: `{"field": "title", "message": "String should have at least 1 character"}`. `field` is a dotted path (`due_date`, `items.0.name`); a problem outside the body is prefixed with where it was found (`query.status`, `path.task_id`). The value the client sent is never echoed back.
- An unexpected failure (500) says only `Something went wrong on our side.`. The real exception is written to the server log with its traceback.

## What it adds

| File | Purpose |
|---|---|
| `app/core/errors.py` | The `AppError` classes (`NotFoundError` 404, `ConflictError` 409, `ValidationProblem` 422, `UnauthorizedError` 401, `ForbiddenError` 403, `RateLimitedError` 429 with `retry_after`), `problem_response`, one handler per kind of failure, and `register_error_handlers(app)` |
| `app/main.py` | Calls `register_error_handlers(app)`. Lab 7's hand-written 422 handler is gone: the new one keeps its property that input containing a NUL character or a lone surrogate gets a 422, never a 500 |
| `app/api/v1/tasks.py`, `users.py` | No more `HTTPException`: an unknown task or user raises `NotFoundError`, a duplicate email `ConflictError`, an unknown `owner_id` a `ValidationProblem` that names the field `owner_id` |
| `app/api/v1/demo.py` | `GET /api/v1/demo/boom` (local only, hidden from the docs) raises an unplanned `RuntimeError` so you can watch the 500 path |

The handlers, in the order FastAPI picks them (the most specific match wins):

| Failure | Status | `type` ends with |
|---|---|---|
| an `AppError` raised by our code | its own | its own slug (`not-found`, `conflict`, `validation-error`, `unauthorized`, `forbidden`, `rate-limited`) |
| request validation (body, query, path) | 422 | `validation-error`, with `errors` |
| the framework's own errors: unknown route, wrong method, ... | 404, 405, ... | the status phrase as a slug (`not-found`, `method-not-allowed`), and the framework's headers such as `Allow` are kept |
| a database `IntegrityError` nobody handled by hand | 409 for a unique violation, otherwise 500 | `conflict` or `internal-error` |
| anything else | 500 | `internal-error` |

Worth knowing:

- `UnauthorizedError`, `ForbiddenError` and `RateLimitedError` are defined now and first used in labs 11 to 13. A `RateLimitedError` makes the handler add a `Retry-After` header. The lab's check raises each of them from a small throwaway app, so they are tested before anything uses them.
- The known database mistakes (duplicate email, unknown owner) are still caught where they happen and turned into 409 and 422. The `IntegrityError` handler is the safety net for the ones nobody thought of.
- When a request fails with a 500, the traceback appears twice in the server terminal: once from our handler (through the standard `logging` module), once from the server itself, which always reports an error that escaped. The client sees neither.
- The error responses are not yet described in `/docs`: documenting them is lab 16.

## Start it

From this folder, copy the settings file once (PowerShell: `Copy-Item .env.example .env`;
bash or zsh: `cp .env.example .env`), start the database and wait until it is healthy:

```
docker compose up -d --wait db
```

create the tables by applying the migrations:

```
uv run alembic upgrade head
```

then start the API:

```
uv run uvicorn app.main:app --reload
```

Without uv, use a virtual environment and pip instead (once):

```
python -m venv .venv
```

Activate it (PowerShell: `.venv\Scripts\Activate.ps1`; bash or zsh: `source .venv/bin/activate`), then:

```
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

If port 5432 is already used on your machine, put `DB_PORT=5433` in `.env` before starting;
both `docker compose` and the API read it.

## See it working

Optionally fill the database first: `uv run python -m app.seed`. Then, in <http://127.0.0.1:8000/docs> or with curl:

- An unknown task: `GET /api/v1/tasks/999999` is a 404 problem. So is `GET /api/v1/users/999999/tasks`, and `GET /api/v1/nope` (a route that does not exist).
- A wrong method: `DELETE /api/v1/health` is a 405 problem, and the response still has its `Allow: GET` header.
- A validation error: `POST /api/v1/tasks` with `{"title": "", "owner_id": "abc", "colour": "red"}` is a 422 whose `errors` lists `owner_id`, `title` and `colour`.
- A duplicate email: `POST /api/v1/users` twice with the same address is a 409 problem; a task with `"owner_id": 999999` is a 422 whose `errors` names `owner_id`.
- An unexpected failure: `GET /api/v1/demo/boom` is a 500 problem with a generic `detail`. Look at the server terminal: the real error, `RuntimeError: secret detail`, is there, with its traceback, and nowhere in the response.

To run the check, from the repository root (it starts its own database on a free port and removes everything afterwards):

```
uv run --project checks pytest checks/test_lab_10.py -v
```

## Reset

Stop the server with Ctrl+C. To stop the database and keep the data: `docker compose down`.
To stop it and delete all stored data, and then build the tables again from the migrations:

```
docker compose down -v
docker compose up -d --wait db
uv run alembic upgrade head
```
