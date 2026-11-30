# Lesson 10: API error handling and exception management

## Outcome

The student can make every error the API produces, ours and the framework's, come out as one RFC 9457 problem document (`application/problem+json`): raise domain exceptions anywhere, handle each kind of failure once, list the bad fields of a validation error, and keep the details of an unexpected failure in the log instead of the response.

## Before recording

- Start folder: a copy of `labs/lab-09-relations-migrations` (suggested name `task-api`; copy the folder, leave out `.venv`; `.env.example` to `.env`). The reference end state is `labs/lab-10-error-handling`; keep it open in a second window. No starter files: everything is typed.
- Typed by hand: the tool (`python tools/typed_lines.py 10`) counts 126 lines against the budget of 160. The steps below add up to 128, because a few lines (an import, the `handle_app_error` return) are typed twice. Per step: error classes 18 (step 2), raising them 6 (step 3), the problem response and its handler 26 (step 4), framework errors 15 (step 5), validation 19 (step 6), unknown owner 6 (step 7), the demo route 3 (step 8), last resort 14 (step 9), the other classes and `Retry-After` 21 (step 10). `app/core/__init__.py` is empty. No new dependencies.
- Docker Desktop must be running; the image `postgres:18` is already pulled. Ports 8000 and 5432 must be free (or `DB_PORT=5433` in `.env`).
- Reset: from the folder you recorded in, run `docker compose down -v`, then delete the folder. Do it before every take. Then `docker compose up -d --wait db`, `uv run alembic upgrade head` and `uv run python -m app.seed` (the duplicate-email demo needs `alice@example.com`, and the unknown-task demo needs the data to exist).
- On screen: editor, one terminal for the server (you will read its output), one for `curl`, a browser tab at `http://127.0.0.1:8000/docs`. `curl` here means `curl` in bash or zsh and `curl.exe` in PowerShell (plain `curl` is an alias for something else there).
- Rehearse the lab once on Windows (PowerShell) with Docker running, then run the finished lab's check: `uv run --project checks pytest checks/test_lab_10.py -v` from the repository root (about 30 seconds).

## Opening

- "Your API's errors are part of its interface. Right now ours has four different shapes."
- A client has to handle failures as carefully as successes: show a message, retry, fix a field, sign in again.
- Today: one format for every error, from our code and from the framework.
- Pay-off: a mobile developer writes one error parser; a log has one place to look.
- Then the dangerous half: what the 500 tells a stranger.

## Concepts

- Errors are API surface: clients code against them. Keyword: contract.
- RFC 9457 problem details: `type`, `title`, `status`, `detail`, `instance`. Keyword: `application/problem+json`. Java analogy: Spring's `ProblemDetail`.
- `type` names the kind (a stable address, not a page); `detail` is this one occurrence. Keyword: machine versus human.
- `status` in the body equals the HTTP status. Keyword: one truth.
- Domain exceptions: the class carries the HTTP meaning; raise anywhere, handle once. Keyword: `AppError`. Java analogy: `@ControllerAdvice`.
- Handlers match by class: the most specific wins, `Exception` is the last resort. Keyword: handler order.
- The framework raises its own errors (unknown route, wrong method): handle Starlette's `HTTPException`, keep its headers (`Allow`). Keyword: not our code.
- Validation: list the bad fields, dotted path, no `body.` prefix. Never echo the input back: lab 7's NUL and surrogate lesson still holds. Keyword: do not echo.
- A 500 says nothing: generic `detail`, the real exception goes to the log. Keyword: log, do not leak.
- `401`, `403`, `429` defined now, used in labs 11 to 13; `429` carries `Retry-After`. Keyword: header.

## Lab walkthrough

Start in the copied lab 9 folder, `.env` in place, database migrated and seeded. Step 1 starts the server with `--reload`; later steps end with a saved file that reloads it. Data lives in PostgreSQL, so a reload loses nothing. Between steps 3 and 4 and between steps 8 and 9 the API answers 500 on purpose; each See says what you should see.

1. Running first (0 lines).
   - **Type:** `uv run uvicorn app.main:app --reload`; leave it running. In the second terminal, make the four requests listed under Break it on purpose, item 1, and put the answers side by side.
   - **Say:** "four mistakes, four answers."
   - **See:** the four bodies of Break it item 1, none with a `type`, a `status` or an `instance`, and the validation one repeats the bad input.
2. The error classes (18 lines).
   - **Type:** an empty `app/core/__init__.py`. `app/core/errors.py`: a one-line module docstring; `class AppError(Exception)` with a docstring, the class attributes `status = 500`, `title = "Internal Server Error"`, `type_slug = "internal-error"` and `errors: list[dict[str, str]] | None = None`, and `__init__(self, detail: str)` that calls `super().__init__(detail)` and sets `self.detail`. Then `NotFoundError(AppError)` (404, `"Not Found"`, `"not-found"`) and `ConflictError(AppError)` (409, `"Conflict"`, `"conflict"`): three attributes each.
   - **Say:** "the class carries the HTTP meaning."
   - **See:** in the second terminal `uv run python -c "from app.core.errors import NotFoundError; e = NotFoundError('x'); print(e.status, e.type_slug, e.detail)"` prints `404 not-found x`. The API is unchanged.
3. Raise our own errors (6 lines).
   - **Type:** in `app/api/v1/tasks.py` import `NotFoundError` from `app.core.errors` and replace the `HTTPException(status_code=404, ...)` line in `get_task_or_404` with `raise NotFoundError("Task not found")`. In `app/api/v1/users.py` import `ConflictError` and `NotFoundError`, drop `HTTPException` from the `fastapi` import, and replace the two raises: `raise ConflictError("Email already registered") from None` and `raise NotFoundError("User not found")`.
   - **Say:** "raised, but nobody catches it yet."
   - **See:** `http://127.0.0.1:8000/api/v1/tasks/999999` is a 500 with the plain text `Internal Server Error`; the server terminal ends with `app.core.errors.NotFoundError: Task not found`. A duplicate email in `/docs` is a 500 too, ending `ConflictError: Email already registered`.
4. One handler for our errors (26 lines).
   - **Type:** in `errors.py` the imports `json` and `FastAPI, Request, Response` (from `fastapi`), and `PROBLEM_TYPE_BASE = "https://taskapi.example/problems/"`, above `AppError`. At the bottom `problem_response(request, status, title, type_slug, detail, errors=None, headers=None) -> Response`: the signature takes four lines, `request`, `status`, `title`, `type_slug`, `detail` and the two optional ones; the body is a dict with `type` (the base plus the slug), `title`, `status`, `detail` and `instance` (`request.url.path`); `errors` is added when it is not `None`; return `Response(json.dumps(body), status_code=status, media_type="application/problem+json", headers=headers)` with a one-line comment on why `json.dumps`. Then `async def handle_app_error(request: Request, exc: AppError) -> Response`, one `return problem_response(request, exc.status, exc.title, exc.type_slug, exc.detail, exc.errors)`, and `register_error_handlers(app: FastAPI) -> None` with `app.add_exception_handler(AppError, handle_app_error)`. In `app/main.py` import `register_error_handlers` and call `register_error_handlers(app)` in `create_app` below the existing `add_exception_handler` line.
   - **Say:** "one function builds every problem."
   - **See:** `curl -i http://127.0.0.1:8000/api/v1/tasks/999999` is a 404 with `content-type: application/problem+json` and the five members: `type` ending `/problems/not-found`, `title` `Not Found`, `status` 404, `detail` `Task not found`, `instance` `/api/v1/tasks/999999`. `/api/v1/users/999999/tasks` is the same with `User not found`, and the duplicate email is a 409 with `type` ending `/problems/conflict`. `/api/v1/nope` and a validation error still have the old shape.
5. The framework's own errors (15 lines).
   - **Type:** imports `re`, `HTTPStatus` (from `http`) and `HTTPException as StarletteHTTPException` (from `starlette.exceptions`). Above `register_error_handlers`, `handle_http_exception(request, exc: StarletteHTTPException) -> Response`: a one-line comment; `phrase` from `HTTPStatus(exc.status_code).phrase` in a `try`, with `except ValueError:` setting `phrase = "Error"`; `slug` from `re.sub(r"[^a-z0-9]+", "-", phrase.lower()).strip("-")`; `detail` is `exc.detail` when it is a string, else the phrase; return `problem_response(request, exc.status_code, phrase, slug, detail, headers=dict(exc.headers or {}))` on three lines. One more `add_exception_handler` line for `StarletteHTTPException`.
   - **Say:** "the framework raises errors too."
   - **See:** `curl -i http://127.0.0.1:8000/api/v1/nope` is a 404 problem with `type` ending `/problems/not-found` and `detail` `Not Found`. `curl -i -X DELETE http://127.0.0.1:8000/api/v1/health` is a 405 problem with `method-not-allowed` and the header `allow: GET` is still there. A validation error still has the old shape.
6. Validation errors (19 lines).
   - **Type:** import `RequestValidationError` (from `fastapi.exceptions`). After `ConflictError`, `class ValidationProblem(AppError)` with 422, `"Unprocessable Content"`, `"validation-error"` and an `__init__(self, errors: list[dict[str, str]])` that calls `super().__init__("The request did not pass validation.")` and sets `self.errors`. Above `register_error_handlers`, `handle_validation_error(request, exc: RequestValidationError) -> Response`: a one-line comment, an `errors` list, a `for item in exc.errors():` loop with `place` (the `loc` without its leading `"body"`), `field` (`"body"` for a `json_invalid` error, else the places joined with dots), `message` (`item["msg"]` without the `Value error, ` prefix) and `errors.append({"field": field or "body", "message": message})`; return `await handle_app_error(request, ValidationProblem(errors))`. One more `add_exception_handler` line. In `app/main.py` delete lab 7's `invalid_request` function and its `add_exception_handler` line, and the imports that only it used (`json`, `Request, Response`, `jsonable_encoder`, `RequestValidationError`); `from fastapi import FastAPI` stays.
   - **Say:** "lab 7's handler becomes one of ours."
   - **See:** in `/docs` POST `/api/v1/tasks` with `{"title": "", "owner_id": "abc", "colour": "red"}`: a 422 problem with `type` ending `/problems/validation-error` and `errors` for `owner_id`, `title` and `colour`, each with `field` and `message`; there is no `input` any more. `GET /api/v1/tasks/abc` is a 422 whose one error has `field` `path.task_id`.
7. An unknown owner is a validation problem (6 lines).
   - **Type:** first look: POST `/api/v1/tasks` with `{"title": "x", "owner_id": 999}`. In `app/api/v1/tasks.py` import `ValidationProblem` next to `NotFoundError` and drop `HTTPException` from the `fastapi` import. Above `get_task_or_404`, `unknown_owner() -> ValidationProblem` returning `ValidationProblem([{"field": "owner_id", "message": "does not match any user"}])`. Replace the two `raise HTTPException(status_code=422, ...)` lines (in `create_task` and `replace_task`) with `raise unknown_owner() from None`.
   - **Say:** "the old 422 got a slug from its phrase."
   - **See:** before the edit the answer has `type` ending `/problems/unprocessable-content` and no `errors`: the framework handler from step 5 caught our `HTTPException`. After it: `/problems/validation-error` with `errors` of one entry, `owner_id`, `does not match any user`. Same for PUT `/api/v1/tasks/1` with `owner_id` 999.
8. A route that breaks (3 lines).
   - **Type:** in `app/api/v1/demo.py` at the bottom the route `@router.get("/boom")`, `async def boom() -> None:` and `raise RuntimeError("secret detail")` with a one-line comment.
   - **Say:** "an unplanned failure, on purpose."
   - **See:** `curl -i http://127.0.0.1:8000/api/v1/demo/boom` is a 500 with `content-type: text/plain` and the body `Internal Server Error`: no problem document. The terminal shows the traceback ending `RuntimeError: secret detail`.
9. The last resort (14 lines).
   - **Type:** imports `logging` and `IntegrityError` (from `sqlalchemy.exc`); above `PROBLEM_TYPE_BASE`, `logger = logging.getLogger("app.errors")`; below it `UNIQUE_VIOLATION = "23505"` with a comment. Above `register_error_handlers`, `handle_integrity_error(request, exc: IntegrityError) -> Response`: a comment; when `getattr(exc.orig, "sqlstate", None) == UNIQUE_VIOLATION` return `await handle_app_error(request, ConflictError("That value is already in use."))`; otherwise return `await handle_unexpected(request, exc)`. Then `handle_unexpected(request, exc: Exception) -> Response`: `logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)` and return `await handle_app_error(request, AppError("Something went wrong on our side."))`. Two more `add_exception_handler` lines: `IntegrityError` and `Exception`.
   - **Say:** "tell the log everything, the client nothing."
   - **See:** `curl -i http://127.0.0.1:8000/api/v1/demo/boom` is a 500 with `content-type: application/problem+json`, `type` ending `/problems/internal-error` and `detail` `Something went wrong on our side.`: no `secret detail` anywhere. The terminal has `Unhandled error on GET /api/v1/demo/boom` and the traceback ending `RuntimeError: secret detail`, then the server's own copy of it.
10. The classes for later labs, `Retry-After`, and the check (21 lines).
    - **Type:** after `ValidationProblem`: `UnauthorizedError` (401, `"Unauthorized"`, `"unauthorized"`), `ForbiddenError` (403, `"Forbidden"`, `"forbidden"`) and `RateLimitedError` (429, `"Too Many Requests"`, `"rate-limited"`, plus an `__init__(self, detail: str, retry_after: int)` that calls `super().__init__(detail)` and sets `self.retry_after` with a one-line comment). In `handle_app_error` add `headers = {}`, then `if isinstance(exc, RateLimitedError):` and `headers["Retry-After"] = str(exc.retry_after)`, and pass `headers` as the last argument of `problem_response` (the return now takes three lines).
    - **Say:** "defined now, used in lab 11."
    - **See:** from the repository root `uv run --project checks pytest checks/test_lab_10.py -v`: all 10 tests pass, among them the one that raises each of the three new errors from a small throwaway app and sees `401`, `403` and `429` with `retry-after: 7`.

## Break it on purpose

- Four shapes side by side. Record this first, as step 1, before any code is typed; the bodies below are the real lab 9 answers. Everything is `content-type: application/json`.
  - Unknown task, `GET /api/v1/tasks/999999`: 404 `{"detail":"Task not found"}`
  - Validation error, `POST /api/v1/tasks` with `{"title": "", "owner_id": 1}` in `/docs`: 422 `{"detail": [{"type": "string_too_short", "loc": ["body", "title"], "msg": "String should have at least 1 character", "input": "", "ctx": {"min_length": 1}}]}`
  - Unknown route, `GET /api/v1/nope`: 404 `{"detail":"Not Found"}`
  - Duplicate email, `POST /api/v1/users` with `{"email": "alice@example.com", "full_name": "Again"}`: 409 `{"detail":"Email already registered"}`
  - Checkpoint: three answers put a sentence in `detail`, one puts a list of objects there, and the validation answer repeats the input. A client cannot tell from the shape which is an error it caused and which one to show a user. Say: "one parser per mistake." Then the unknown owner, a fifth wording of the same idea (`{"detail":"owner_id does not match any user"}`), if time allows.
- Leak a stack trace in a 500. In `errors.py` add `import traceback`, and in `handle_unexpected` change the detail to `"".join(traceback.format_exception(exc))`. `curl -i http://127.0.0.1:8000/api/v1/demo/boom`. Checkpoint: the 500 is a problem document again, but `detail` is the whole traceback: file paths of the machine, the library files and line numbers, the line `raise RuntimeError("secret detail")`. Discuss what a stranger learns: the framework, the folder layout and the operating system, where the code lives, sometimes a SQL statement, a host name or a secret in a message. Say: "a free map for an attacker." Fix: delete both edits; `boom` is generic again, and the log still has the traceback, which only your team can read.

## Recap and next lesson

- One error format: a problem document with `type`, `title`, `status`, `detail`, `instance`, and `errors` for validation; raise a class, handle it once.
- Handle the framework's errors too, or the client sees two formats; never echo the input back.
- A 500 says nothing about the cause; the log says everything.
- Next: lesson 11, authentication with JWT: `UnauthorizedError` gets its first use.

## Timing

- Opening: 2 min
- Concepts: 7 min
- Lab walkthrough: 17 min
- Break it on purpose: 5 min
- Recap and next lesson: 2 min
