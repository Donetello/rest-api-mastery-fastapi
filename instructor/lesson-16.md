# Lesson 16: API documentation and OpenAPI

## Outcome

The student can make FastAPI's generated OpenAPI document complete and honest: an app front page with tags, a written summary and a readable `operationId` on every operation, every error answer documented as an RFC 9457 `Problem` (`application/problem+json`) instead of FastAPI's default 422, examples on the schemas, and a deterministic `openapi.json`. They have diffed that document against the contract from lesson 3 with a strict `contract_check`, fixed the drifts in the API and versioned the contract where the contract was the one that was wrong (1.1.0 with a changelog), and generated a Postman collection from it.

## Before recording

- Start folder: a copy of `labs/lab-15-testing-pytest` (suggested name `task-api`; copy the folder, leave out `.venv` and `starter`; `.env.example` to `.env`). The reference end state is `labs/lab-16-openapi-docs`; keep it open in a second window. The behaviour of the API does not change, with one exception in "Break it on purpose" (`GET /health`).
- Eighteen starter files, from `labs/lab-16-openapi-docs/starter/`, copied in before you start recording. Say what they are when you copy them; none is typed, and none changes what the API does. Documentation is repetitive; the lesson is the mechanism.
  - `contract/openapi.yaml` and `contract/CHANGELOG.md`: contract version 1.1.0 (the lesson 3 contract plus 15 response entries: `429` and `422` on the operations that really answer them, and `info.version` 1.1.0) and its changelog (each addition and why). Do not copy these two in at the start: copy `labs/lab-03-contract-design/openapi.yaml` to `contract/openapi.yaml` instead (make the `contract` folder) and copy the two starter files in at step 12, where the contract is amended on camera.
  - `scripts/__init__.py`, `scripts/contract_check.py`, `scripts/make_postman.py`: the contract check (reads the YAML, compares operations, statuses in both directions and property names, prints what differs) and the Postman generator (standard library only). Read the top docstring of each aloud; you run both, you do not type them.
  - `app/core/openapi.py`: `operation_id` (the function's name in camelCase), `document_problem_media_type` (renames every 4xx and 5xx entry of the generated document to `application/problem+json`) and `location_header`. Read `operation_id` aloud; the other two are plumbing.
  - `app/api/v1/auth.py`, `app/api/v1/users.py`, `app/api/v1/admin.py`, `app/api/v1/exports.py`, `app/api/v1/health.py`: the routers with their summaries, descriptions and `response_description`, but without the error `responses`. `auth.py` also has its functions renamed to `register_user` and `refresh_tokens`, so the operation ids read well. `exports.py` already documents the CSV answer of the download route.
  - `app/api/v1/tasks.py`: the same, without the summaries and without the error `responses`: you type those.
  - `app/schemas/user.py`, `app/schemas/auth.py`, `app/schemas/export.py`: the models with their examples (`json_schema_extra`).
  - `app/schemas/common.py`: the page, the query, and `Problem` and `ProblemField` (the model of every error answer, with an example), without `HealthStatus`, which you type at the end. `app/schemas/task.py`: the task models with their examples, except the one on `TaskRead`.
  - `tests/test_openapi.py`: seven tests of the document (unique operation ids, every error answer is a `Problem`, the security scheme, examples, no demo routes, `openapi.json` is current, `/docs` is served) without the summary test that you type. It imports the export script, so only run it from step 2 on, and only the tests a step names.
- Typed by hand: 151 lines on camera, none typed and then replaced; `python tools/typed_lines.py 16` counts the same 151. Per step: app front page 21 (step 1), the export script 22 (step 2), the operation-id rule 3 (step 3), the summary test 8 (step 4), summaries 6 (step 5), `PROBLEM_RESPONSES` and the Tasks router 24 (step 6), the other Tasks statuses 15 (step 7), the other routers 21 (step 8), the example 19 (step 9), nothing in step 10, the PyYAML dependency 1 (step 11), nothing in step 12 (two starter files are copied); in "Break it on purpose" 11.
- Docker Desktop must be running and the image `postgres:18` pulled; the database is needed only for the test runs (`docker compose up -d --wait db`), not for documenting. Port 5432 must be free (or `DB_PORT=5433` in `.env`). Port 8000 must be free: the API runs with `uv run uvicorn app.main:app --reload --no-proxy-headers` in the first terminal for the whole walkthrough; everything else runs in the second terminal.
- Reset: delete the folder you recorded in and make a fresh copy of lab 15 with the starter files in place (`docker compose down -v` first if you want an empty database). Nothing else is stored.
- On screen: editor with the folder tree open, two terminals (server, commands), a browser tab on `http://127.0.0.1:8000/docs` that you reload after each step. A text editor view of `openapi.json` helps in steps 2 and 3.
- Rehearse the lab once on Windows (PowerShell) with Docker running, including both Break it items, then run the finished lab's check: `uv run --project checks pytest checks/test_lab_16.py -v` from the repository root (about two minutes: it runs this lab's suite, the export and the contract check with deliberate drifts, the Postman generator, and the live server against the committed `openapi.json`).
- If the take runs long: skip the identical-file rerun in step 2, the `operationId` search in step 3 and the Postman JSON tour in step 10 (say what is in it); read the thirteen difference lines of step 11 as a count, not line by line. Drop the Break it item "Let the documentation drift" or show it from a pre-recorded run; keep "Fix the two real drifts".

## Opening

- "In lesson 3 we wrote a contract. Did we keep our promise? Let's diff it."
- Thirteen lessons later nobody has looked: the contract is a YAML file, the API is code, and each can drift from the other without a single test noticing.
- Who reads the documentation? A person in `/docs`, a client generator turning it into methods, Postman, a reviewer. One document serves all four; today it is mediocre.
- Plan: make the generated document good, write it to a file, hold it up against the contract, and see what disagrees. Almost no behaviour changes; all of it is what the API says about itself.

## Concepts

- OpenAPI: the contract in machine form. Lesson 3 wrote it by hand; FastAPI writes it from the code and serves it at `/openapi.json`; `/docs` and `/redoc` read it. Keyword: one document.
- The front page: `title`, `version`, `description`, `contact`, and `openapi_tags` with a sentence per tag. Keyword: first impression.
- Summary: one line per operation, shown in lists. Without it FastAPI turns the function name into `List Tasks`. Keyword: written by a human.
- `operationId`: the method name a generated client gets. Default `list_tasks_api_v1_tasks_get`; ours `listTasks`. Keyword: client method.
- `responses`: what a route can answer besides success. FastAPI documents a default 422 with its own `HTTPValidationError`, which is not our format. Keyword: every status.
- `Problem`: the model of every error answer, media type `application/problem+json`. The table describes; the handlers decide. Keyword: describe, not decide.
- Examples: `json_schema_extra` on the model; they appear in `/docs` and become Postman bodies. Keyword: example value.
- A deterministic export: sorted keys, a final newline, no date, no server, no database. A changed file means a changed API. Keyword: diffable.
- The contract check: operations, success status, error statuses in both directions, property names; `pending.txt` for what is promised and not built yet. Keyword: promise kept?
- A contract can be wrong too: it left out statuses the API really returns (rate limit, validation). Fix the contract in the open: new version, changelog. Keyword: versioned.

## Lab walkthrough

Start in the copied lab 15 folder with the sixteen starter files (all but the two contract files), the lesson 3 contract at `contract/openapi.yaml` and `.env` in place. In the first terminal run `uv run uvicorn app.main:app --reload --no-proxy-headers` and leave it running; the second terminal is for everything else. Reload `/docs` after each step. Until lab 7 the store was in memory; here nothing is stored in the API's memory and the database is not touched until a test runs, so `--reload` loses nothing. Step 4 onward uses pytest: start the database first with `docker compose up -d --wait db`. Use `--no-cov` on every partial run.

1. The front page (21 lines).
   - **Type:** in `app/main.py`, above `lifespan`, `DESCRIPTION = """` with three lines of text (what the API is, how to sign in, that every error is `application/problem+json`) and `"""`; then `TAGS = [...]`: six dictionaries with `name` and `description`, in the order Health, Auth, Users, Tasks, Exports, Admin (save). In `create_app`, replace the `settings = get_settings()` line and the `FastAPI(...)` line by `app = FastAPI(` with `title="Task Management API"`, `version="1.1.0"`, `description=DESCRIPTION`, `contact={"name": "Task API course", "url": "https://taskapi.example/support"}`, `openapi_tags=TAGS` and `lifespan=lifespan`, then `)` (save). Delete the now unused `from app.config import get_settings`.
   - **Say:** "the front page first."
   - **See:** `/docs` after the reload: the title with `1.1.0` next to it, the description with the two code spans, a contact link, and six tag sections each with its sentence. The operations are still named `List Tasks`, `Create Task`: FastAPI made those from the function names.
2. The export (22 lines).
   - **Type:** new file `scripts/export_openapi.py`: a docstring (what it writes, usage, no database or server needed, same file every time), `import json`, `os`, `sys`, `from pathlib import Path`, the line `os.environ.setdefault("SECRET_KEY", ...)` with a placeholder value and a comment (settings refuse to load without a key; a document needs none), `from app.main import create_app` with `# noqa: E402`, `def render_document() -> str:` (build `create_app().openapi()` and return `json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"`), `def main(argv)` (target is `argv[0]` or `openapi.json`, `write_bytes(...encode("utf-8"))` with a comment, print `wrote`, return 0) and the `if __name__ == "__main__"` guard.
   - **Say:** "no server, no database."
   - **See:** in the second terminal `uv run python -m scripts.export_openapi` prints `wrote openapi.json`. Open the file: about 1,450 lines, keys in alphabetical order, `"title": "Task Management API"`, and `"operationId": "list_tasks_api_v1_tasks_get"`. Run it again: the file is identical.
3. Operation ids (3 lines).
   - **Type:** in `app/main.py`, extend the import from the starter's module: `from app.core.openapi import document_problem_media_type, operation_id` (save). In the `FastAPI(` call add `generate_unique_id_function=operation_id,` with a comment (one rule for every operationId), and below the call `document_problem_media_type(app)`. Read the starter's `operation_id` aloud (split the name at the underscores, join in camelCase) and say what the second function will do: its effect first shows in step 6.
   - **Say:** "the name a client gets."
   - **See:** export again and search the file for `operationId`: `listTasks`, `getTask`, `createExport`, `getCurrentUser`, sixteen in all, none with `_api_v1_` in it.
4. A test that wants written summaries (8 lines).
   - **Type:** in `tests/test_openapi.py`, above `test_operation_ids_are_unique_and_read_like_method_names`: `def test_every_operation_has_a_summary_and_a_tag(document: dict):`, `undocumented = [f"{method} {path}" for method, path, operation in operations(document) if ...]` written as a comprehension over several lines, whose condition is `not operation.get("tags")` or the summary without spaces, lower-cased, equal to the operationId lower-cased, with a comment (FastAPI's own summary, `List Tasks`, does not count), then `assert undocumented == []`.
   - **Say:** "red before green."
   - **See:** `uv run pytest tests/test_openapi.py -k summary --no-cov -p no:randomly` fails with `Left contains 6 more items, first extra item: 'GET /api/v1/tasks'`: the six Tasks operations. Everything else was documented by the starter.
5. Summaries on the Tasks router (6 lines).
   - **Type:** in `app/api/v1/tasks.py`, one `summary="..."` line above each `response_description` of the six decorators, in this order: "List my tasks, one page at a time", "Create a task owned by the caller", "Read one of my tasks", "Replace a task (send every field)", "Change some fields of a task", "Delete a task".
   - **Say:** "one line a person wrote."
   - **See:** the same pytest command prints `1 passed`. `/docs` after the reload: the Tasks section reads like the lesson 3 contract.
6. `PROBLEM_RESPONSES`, and the router that uses it (24 lines).
   - **Type:** in `app/core/errors.py`: `from app.schemas.common import Problem` below the other imports (save). Above `class AppError` a two-line comment (the table describes the answers; the handlers build them), `PROBLEM_RESPONSES: dict[int, dict] = {` with three entries, each a dictionary with `"model": Problem` and a `"description"`: `401` (and the header `WWW-Authenticate`, `{"schema": {"type": "string"}}`), `404` and `429` (and the header `Retry-After`, `{"schema": {"type": "integer"}}`); then `def problem_responses(*statuses: int) -> dict[int, dict]:` with a docstring and `return {status: PROBLEM_RESPONSES[status] for status in statuses}` (save). In `app/api/v1/tasks.py` add `problem_responses` to the `from app.core.errors import` line (save), and in the `APIRouter(` call `responses=problem_responses(401, 429),` with a comment (what every route here can answer).
   - **Say:** "documented once, used everywhere."
   - **See:** `/docs`, open `GET /tasks/{task_id}`: next to `200` and `422` there are now `401` and `429`, both with the `Problem` example and media type `application/problem+json`; the `429` lists a `Retry-After` header. The Schemas section at the bottom has a new `Problem`, and still `HTTPValidationError`.
7. The status each Tasks route answers (15 lines).
   - **Type:** in `app/core/errors.py`, a `422` entry between `404` and `429` (description: the request is well-formed but breaks a rule, the errors array names each field) (save). In `app/api/v1/tasks.py`: `from app.core.openapi import location_header` (save); then `responses=problem_responses(422),` on the list route; on the create route `responses={`, `201: location_header("URL of the new task, for example /api/v1/tasks/42."),`, `**problem_responses(422),`, `},`; and `responses=problem_responses(404, 422),` on get, replace, update and delete.
   - **Say:** "only what it can really answer."
   - **See:** `/docs`: `GET /tasks/{task_id}` shows `200`, `401`, `404`, `422` and `429`, the `422` as a `Problem` (a `Problem`, not the default). `POST /tasks` shows a `Location` header on the `201`. `HTTPValidationError` is still in the Schemas list: the other routers have not said anything yet. Run `uv run pytest tests/test_openapi.py -k error_answer --no-cov -p no:randomly`: it fails and names the first route still on the default: `POST /api/v1/auth/login 422`.
8. The other routers (21 lines).
   - **Type:** in `app/core/errors.py`, a `403` entry (one line: signed in, but not allowed) before `404` and a `409` entry (the request clashes with the current state) before `422` (save). `app/api/v1/auth.py`: add `problem_responses` to the errors import, then `responses=problem_responses(409, 422),` on register, `(401, 422, 429)` on login, `(401, 422)` on refresh and on logout. `app/api/v1/users.py`: import, then `(401)`. `app/api/v1/admin.py`: import, then `(401, 403)`. `app/api/v1/exports.py`: extend the errors import and add `from app.core.openapi import location_header`; in the router `responses=problem_responses(401, 429),`; on create `responses={202: location_header("URL of the export, for example /api/v1/tasks/exports/7.")},`; `(404, 422)` on get; and inside the download route's `responses` dictionary `**problem_responses(404, 409, 422),`.
   - **Say:** "the same table, six routers."
   - **See:** the Schemas section of `/docs` no longer lists `HTTPValidationError` or `ValidationError`. The `error_answer` test from step 7 now prints `1 passed`. Open `POST /auth/login`: `200`, `401`, `422`, `429`.
9. An example on a schema (19 lines).
   - **Type:** first run `uv run pytest tests/test_openapi.py -k example --no-cov -p no:randomly`: `assert ['TaskRead'] == []`. In `app/schemas/task.py`, replace the one-line `model_config = ConfigDict(from_attributes=True)` of `TaskRead` by `model_config = ConfigDict(`, `from_attributes=True,`, `json_schema_extra={"examples": [{...}]}` written over lines with the ten fields: `id` 42, `title` "Write the lesson", `description`, `status` "in_progress", `priority` "high", `due_date` "2027-01-15", `completed_at` None, `owner_id` 1 and two timestamps, then the closing brackets.
   - **Say:** "show, don't describe."
   - **See:** `/docs`, Schemas, `TaskRead`: the Example Value is the task you typed, and the same example is on every other model (from the starter). The examples test passes. Run `uv run pytest tests/test_openapi.py --no-cov -q`: one test still fails, the one that says `openapi.json` is out of date: the file in the folder is from step 3.
10. Export and Postman (0 lines).
   - **Type:** nothing. Run `uv run python -m scripts.export_openapi`, then `uv run python -m scripts.make_postman`, then `uv run pytest tests/test_openapi.py --no-cov -q`.
   - **Say:** "regenerate, never edit."
   - **See:** two `wrote` lines for the collection and the environment, and `8 passed`. Open `postman/task-api.postman_collection.json`: six folders named like the tags, sixteen requests named by their summaries, `{{baseUrl}}` in every URL, `"type": "bearer"` on the protected ones and `noauth` on login, and a test script on the login request that stores `access_token` and `refresh_token`. Import it in Postman only if you have time; `local.postman_environment.json` is the environment with `baseUrl`.
11. Did we keep our promise? (1 line).
   - **Type:** `uv add --dev pyyaml==6.0.4` (the contract check reads YAML). Then `uv run python -m scripts.contract_check contract/openapi.yaml openapi.json`, against the lesson 3 contract you put in place before recording.
   - **Say:** "the diff, at last."
   - **See:** `FAILED: 13 difference(s) between the contract and the API`. Eleven lines read `ERRORS   ... not in the contract`: `DELETE /tasks/{task_id}: not in the contract: [422, 429]`, `POST /auth/login: ... [422]` and so on. They are real: the API answers `429` on every `/tasks` and `/tasks/exports` route (the rate limiter, lesson 13, came after the contract) and `422` on bad ids, forms and bodies. The other two are `MISSING  GET /health/ready` and `SCHEMA   HealthStatus: in the contract, not in the API`. Everything else, sixteen operations, every success status and every property of every schema, matches. Our documentation is right; the contract forgot.
12. The contract was wrong too (0 lines).
   - **Type:** nothing. Copy `contract/openapi.yaml` (version 1.1.0) and `contract/CHANGELOG.md` from `starter/` into `contract/`. Show the difference from the lesson 3 contract in the editor (compare the two files): one version line and fifteen added `$ref` response entries, nothing removed. Open the changelog: each addition and one line on why. Run the check again.
   - **Say:** "the contract was wrong too, so we version it."
   - **See:** `FAILED: 2 difference(s)`: only `MISSING  GET /health/ready` and `SCHEMA   HealthStatus` are left, and a `note` line for each of three schemas that only the API has (a note never fails). Those two are real: the first is promised and not built, the second is the API over-promising or the contract under-promising, and Break it settles them.

## Break it on purpose

- Fix the two real drifts the check still shows. First `contract/pending.txt` (2 lines): a comment line saying these operations are promised and not built yet, and `GET /health/ready`. Run the check again. Say: "promised, not built yet." One difference is left, `HealthStatus`. Then, in this order, `app/schemas/common.py`: `class HealthStatus(BaseModel):` with `model_config = ConfigDict(json_schema_extra={"examples": [{"status": "ok"}]})` and `status: str` (3 lines); `app/api/v1/health.py`: add `from app.schemas.common import HealthStatus` (save), add `response_model=HealthStatus,` to the decorator, change the function to `def health() -> HealthStatus:` returning `HealthStatus(status="ok")` (save), and delete the unused `get_settings` import (4 lines). Say: "the contract never promised those." Open `http://127.0.0.1:8000/api/v1/health` (reload): `{"status":"ok"}`. Before the change the body also said `app` and `environment` to anyone who asked; the contract never listed them, so the response model drops them. Run `uv run pytest tests/test_health.py --no-cov -p no:randomly`: `test_health_reports_the_test_configuration` fails with `Right contains 2 more items`. Change the test's expected body to `{"status": "ok"}` and rename the test to `test_health_says_only_that_the_process_is_up` (2 lines). Export again and run the check: `OK: the API keeps the contract's promises`, with one `pending` line for `GET /health/ready`. Run `uv run pytest --no-cov -q` once: `142 passed`.
- Let the documentation drift. In `app/api/v1/tasks.py` comment out the line `responses=problem_responses(404, 422),` of `get_task` (comment it out with the editor shortcut, nothing is typed). Run the export and the check. Say: "the check reads the file." `ERRORS   GET /tasks/{task_id}: not documented: [404]` and `FAILED: 1 difference(s)`: the contract promises a 404 here and the document no longer says so, though the route still answers it. Uncomment the line, export again, run the check: `OK`. The test suite would have caught it too: run `uv run pytest tests/test_openapi.py --no-cov -q` before re-exporting and `test_the_committed_openapi_json_is_what_the_app_generates` fails.

## Recap and next lesson

- The document is generated from the code, so every route has to say what it does: summary, tag, statuses, examples.
- Errors are documented as the same `Problem` they are on the wire; a table describes, the handlers decide, tests and the check keep them honest.
- Export it deterministically and diff it against the contract: drift shows up as a line, not a surprise in production.
- Next: lesson 17, calling an external API from ours: a client, timeouts, retries and what to do when the other side is down.

## Timing

- Opening: 2 min
- Concepts: 8 min
- Lab walkthrough: 15 min
- Break it on purpose: 4 min
- Recap and next lesson: 2 min
