# Lab 16: API documentation and OpenAPI

In lesson 3 the course wrote an OpenAPI contract by hand (`labs/lab-03-contract-design/openapi.yaml`). Since lesson 4 FastAPI
has been writing a document of its own, from the code, at `/openapi.json`. This lab makes that document good (summaries, tags,
operation ids, every error answer as a `Problem`, examples), writes it to a file the same way every time, and then diffs it
against the contract: did the API keep its promises? The behaviour of the API is lab 15's, with one deliberate exception
(`GET /health`, see "What the check found").

Docker Desktop (or Docker Engine with the Compose plugin) must be running for the test suite; documenting the API needs no database.

## What it adds

| File | Purpose |
|---|---|
| `app/main.py` | the API's front page: title, version `1.1.0` (the contract version it implements), description, contact, tag descriptions, and the two rules below |
| `app/core/openapi.py` | `operation_id` (the function's name in camelCase, so a generated client gets `listTasks()`), `document_problem_media_type` (renames every error answer to `application/problem+json`) and `location_header` |
| `app/core/errors.py` | `PROBLEM_RESPONSES`, a table from status code to its documentation (the `Problem` model, a description, the `WWW-Authenticate` and `Retry-After` headers), and `problem_responses(404, 422)` to pick the ones a route can answer |
| `app/schemas/common.py` | `Problem` (RFC 9457, with the optional `errors` list of `{field, message}`) and `HealthStatus`: models for the documentation only, the error handlers are unchanged |
| every router in `app/api/v1/` | a `summary` and a `response_description` for every operation, and `responses=problem_responses(...)` naming the error statuses it really answers |
| `app/schemas/*.py` | an example on every schema (`json_schema_extra={"examples": [...]}`), shown in `/docs` and used for the Postman request bodies |
| `scripts/export_openapi.py` | `python -m scripts.export_openapi` writes `openapi.json`: sorted keys, a final newline, no timestamps, no database and no server needed |
| `openapi.json` | the generated document, committed; a test fails when it is out of date |
| `contract/openapi.yaml` | the contract, version 1.1.0: the lab 3 contract plus exactly the response entries it forgot (see "What the check found"). `labs/lab-03-contract-design/` is untouched |
| `contract/CHANGELOG.md` | what 1.1.0 added to 1.0.0, and why |
| `contract/pending.txt` | contract operations that are not built yet, one `METHOD path` per line: here `GET /health/ready` (lab 19 builds it and empties the file) |
| `scripts/contract_check.py` | `python -m scripts.contract_check contract/openapi.yaml openapi.json`: strict, prints the differences and exits 1, or exits 0 |
| `scripts/make_postman.py` | writes the Postman collection and environment from `openapi.json` (standard library only) |
| `postman/` | `task-api.postman_collection.json` (v2.1: one request per operation, a folder per tag, bearer auth on the protected ones, a test script on login and refresh that stores the tokens) and `local.postman_environment.json` (`baseUrl` = `http://localhost:8000/api/v1`) |
| `tests/test_openapi.py` | eight tests of the document: every operation has a written summary and a tag, operation ids are unique, every error answer is a `Problem`, the security scheme, examples, no demo routes, `openapi.json` is current, and `/docs` is served |
| `pyproject.toml` | PyYAML (dev), which the contract check uses to read the YAML contract |

## How it works

- **The document is generated, so it is only as good as what the routes say.** FastAPI reads the path, the parameters, the
  models and the status codes by itself. A route says the rest: `summary` (one line for lists), `response_description`,
  `responses` (what else it can answer). Without a summary FastAPI makes one from the function name (`List Tasks`), so the test
  does not accept a summary that is the operation id spelled with spaces.
- **Operation ids.** `FastAPI(generate_unique_id_function=operation_id)` applies one rule to every route: the function's name
  in camelCase. `list_tasks` becomes `listTasks`, as in the contract. The default (`list_tasks_api_v1_tasks_get`) makes a
  generated client's methods unreadable.
- **Errors are `application/problem+json`, in the document as on the wire.** Documenting an extra response with a model gives
  `application/json`, so `document_problem_media_type` renames every 4xx/5xx entry after FastAPI built the document. FastAPI
  also adds a `422` with `HTTPValidationError` to every route that has parameters or a body unless the route declares its own:
  every such route lists `422` in `problem_responses(...)`, so `HTTPValidationError` never appears. `PROBLEM_RESPONSES` only
  describes; the handlers in `errors.py` build the real answers, and the live check compares the two.
- **Public routes carry no lock.** A route that depends on `OAuth2PasswordBearer` (through `get_current_user`) gets the
  `OAuth2PasswordBearer` security requirement; register, login, refresh, logout and health do not. The scheme is OAuth2 password
  with `tokenUrl` `/api/v1/auth/login`, so the Authorize button in `/docs` logs in with the form.
- **Local-only routes stay out.** The demo routes of lesson 5 are mounted only when `ENVIRONMENT` is `local` and have
  `include_in_schema=False`; they are not in the document.
- **The export is deterministic.** `json.dumps(..., indent=2, sort_keys=True)` plus a newline, written as bytes. Setting a
  placeholder `SECRET_KEY` first lets the settings load without a `.env`; the title is a constant, not a setting, so the file does
  not depend on the environment. The same code and the same file mean a change in `openapi.json` is always a change in the API.
- **What the contract check compares.** The set of (method, path) (the contract's paths are relative to its server URL
  `/api/v1`; the generated document has the prefix in the path, so it is stripped); each operation's success status; its
  error statuses, in both directions (a status the contract declares and the API does not document fails, and so does a
  status the API documents and the contract does not declare); and the property names of every schema the contract names.
  Operations in `pending.txt` are skipped and reported as pending; one that the API does build is an error, so the list
  cannot go stale. Schemas only the API has are printed as `note`, never as a failure.
- **Postman is generated, not drawn.** `make_postman.py` walks `openapi.json`: a folder per tag in the API's own order, a
  request per operation named by its summary, path parameters as Postman variables, query parameters (off until ticked), a body
  from the schema's example. The collection variables `baseUrl`, `access_token` and `refresh_token` are filled by the test
  script of the login and refresh requests. Nothing in the files is a real secret: the sample account `ada@example.com` does not
  exist until you send "Create an account".

## What the check found

The first run of the check on lab 15's API, before anything was documented, printed 18 differences. They are of three kinds.

**1. Documentation only** (the API was right, it just did not say so):

| Found | Resolved by |
|---|---|
| Fifteen operations declared none of the error statuses the contract promises (`401`, `404`, `409`, `403`, `429`), and the `Problem` schema did not exist | `PROBLEM_RESPONSES` and `problem_responses(...)` on every route; the `Problem` model |
| A route with validation answered `422` documented as `HTTPValidationError`, not a `Problem` | Every such route declares `422` itself and the media type is renamed; the old schema never appears |
| `GET /health/ready` is in the contract, not in the API | Not built until lab 19: listed in `contract/pending.txt`. The check reports it as pending, and an error if the API ever builds it without the line being removed |

**2. Behaviour that over-promised** (the API did more than the contract allowed):

| Found | Resolved by |
|---|---|
| `HealthStatus` is in the contract (`status` only); the API had no such schema, and its body had two more fields, `app` and `environment` | The behaviour changed, on purpose: `GET /health` answers `{"status": "ok"}` with `response_model=HealthStatus`. The two fields told every anonymous caller which environment this was and were never promised; `tests/test_health.py` changed with it |

**3. The contract was incomplete** (the API really answers these, the contract forgot them): once the documentation was right,
the strict check still failed on eleven operations. `429` on every `/tasks` and `/tasks/exports` operation (the rate limiter
is a dependency of both routers; lesson 13 came after the contract, which listed it on `GET /tasks` and login only) and `422`
on the id routes (`task_id` and `export_id` are validated to 1 to 2,147,483,647) and on login, refresh and logout (a malformed
form or body). Resolved by amending the contract in the open: `contract/openapi.yaml` is version 1.1.0, the lab 3 contract plus
those 15 response entries and a new `info.version`, nothing else; `contract/CHANGELOG.md` lists each addition and why. The lab 3
folder is untouched, and `checks/test_lab_16.py` proves that 1.1.0 differs from it only by the version and added `422` and `429`
`$ref` entries. The API's own `version` is 1.1.0, the contract version it implements.

## Start it

From this folder, copy the settings file (PowerShell: `Copy-Item .env.example .env`; bash or zsh: `cp .env.example .env`).
Then create the tables and the demo data and start the API (the database is only needed for the requests and the tests;
documenting does not touch it):

```
docker compose up -d --wait db
uv run alembic upgrade head
uv run python -m app.seed
uv run uvicorn app.main:app --reload --no-proxy-headers
```

Open `http://127.0.0.1:8000/docs`: the title and version, the description, the tag sections with their descriptions, a
summary on every operation, `Problem` for every error, an example for every schema. Click Authorize, log in with
`alice@example.com` and `Password123!`, and try a route.

In a second terminal:

```
uv run python -m scripts.export_openapi
uv run python -m scripts.contract_check contract/openapi.yaml openapi.json
uv run python -m scripts.make_postman
uv run pytest
```

The export prints `wrote openapi.json`. The check prints one `pending` line, three notes about schemas only the API has, and `OK: the API keeps the contract's
promises`. The Postman script writes both files in `postman/`. The suite ends with about 142 passed and `Required test coverage
of 85% reached` (`scripts/` is outside `--cov=app`). If port 5432 is already used on your machine, put `DB_PORT=5433` in `.env`
before starting.

Without uv, use a virtual environment and pip (once): `python -m venv .venv`, activate it (PowerShell:
`.venv\Scripts\Activate.ps1`; bash or zsh: `source .venv/bin/activate`), then
`pip install -r requirements.txt pytest==9.2.0 pytest-asyncio==1.5.0 pytest-cov==7.1.0 pytest-randomly==5.1.0 httpx==0.29.0 pyyaml==6.0.4`
and run the commands above without `uv run`.

## See it working

- `/docs`: every operation has a written summary; open `GET /tasks/{task_id}`: `200`, `401`, `404`, `422` and `429`, all
  errors as `application/problem+json` with the `Problem` example. The Schemas section at the bottom lists no
  `HTTPValidationError`.
- `openapi.json`: `"operationId": "listTasks"`, `"version": "1.1.0"`, and `"application/problem+json"` wherever an error is
  described.
- Import `postman/task-api.postman_collection.json` and `postman/local.postman_environment.json` in Postman and pick the
  environment "Task API (local)". Send "Create an account", then "Exchange email and password for a token pair": the test script
  stores both tokens, and "Who am I?" now works. Postman can also import `openapi.json` directly; the generated collection adds
  the folders, the stored tokens and the bodies.
- Break the promise on purpose: in `app/api/v1/tasks.py` delete `404, ` from the `responses=problem_responses(404, 422)` of
  `get_task`, run the export and the check: `ERRORS   GET /tasks/{task_id}: not documented: [404]` and exit code 1. Put it back.
- Run the repository's own check, from the repository root (it runs this lab's suite, the export and the contract check with
  and without deliberate drifts, the Postman generator, and the live server against the committed document):

```
uv run --project checks pytest checks/test_lab_16.py -v
```

## Reset

Stop the server with Ctrl+C. To stop the database and keep the data: `docker compose down`.
To stop it and delete all stored data (the test database too, which compose then creates again):

```
docker compose down -v
docker compose up -d --wait db
```

If you changed the API on purpose, regenerate the files so the tests pass again: `uv run python -m scripts.export_openapi` and
`uv run python -m scripts.make_postman`.

## starter/

Documentation that is not the point of the lesson. Copy it over the lab 15 folder before you start; nothing in it changes what
the API does, and the API still starts with it in place.

| File | What it is |
|---|---|
| `starter/contract/openapi.yaml`, `starter/contract/CHANGELOG.md` | contract 1.1.0 and its changelog; the lesson copies the lab 3 contract in first and these two on camera |
| `starter/scripts/__init__.py`, `starter/scripts/contract_check.py`, `starter/scripts/make_postman.py` | the contract check and the Postman generator; the export script is typed |
| `starter/app/core/openapi.py` | `operation_id`, `document_problem_media_type`, `location_header` |
| `starter/app/api/v1/auth.py`, `users.py`, `admin.py`, `exports.py`, `health.py` | the routers with their summaries, descriptions and response descriptions, but without the error `responses`, which are typed |
| `starter/app/api/v1/tasks.py` | the same, without the summaries and the `responses` |
| `starter/app/schemas/user.py`, `auth.py`, `export.py` | the models with their examples |
| `starter/app/schemas/common.py` | the page, the query, `Problem` and `ProblemField`, with their examples (without `HealthStatus`) |
| `starter/app/schemas/task.py` | the task models with their examples, except the one on `TaskRead` |
| `starter/tests/test_openapi.py` | the tests of the document, without the summary test that is typed |
