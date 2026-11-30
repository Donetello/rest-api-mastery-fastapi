# Lab 15: automated API testing with pytest

Until now only the course's own checks proved that the API works, and you proved it by clicking around in
`/docs`. This lab gives the application its own test suite: one command runs about 130 tests in about fifteen
seconds, and tells you which line of behaviour broke. The application code is exactly lab 14's; everything new
is in `tests/`.

Docker Desktop (or Docker Engine with the Compose plugin) must be running.

## What it adds

| File | Purpose |
|---|---|
| `tests/conftest.py` | the fixtures: `engine` (migrated test database, once per run), `session` (one test's rolled-back session), `app_under_test`, `client`, `auth_client`, `other_client`, `admin_client`, `user`, `other_user`, `admin_user`, `email_sender` |
| `tests/environment.py` | the test settings (fake `SECRET_KEY`, `ENVIRONMENT=test`, low rate limits) and the rule that the database name must end in `_test` |
| `tests/database.py` | creates `taskapi_test` if it is missing and runs `alembic upgrade head` on it |
| `tests/factories.py` | `make_user(session, **overrides)` and `make_task(session, owner, **overrides)` |
| `tests/fakes.py` | `FakeEmailSender`, which keeps messages in a list |
| `tests/test_health.py`, `test_auth.py`, `test_tasks_crud.py`, `test_tasks_query.py`, `test_authorization.py`, `test_exports.py`, `test_errors.py`, `test_isolation.py` | the API tests: every endpoint's success path, and its 401, 403, 404, 409, 422 and 429 answers |
| `tests/unit/` | tests with no database and no HTTP: `security.py`, the in-memory rate-limit store (with a clock the test moves by hand), the e-mail outbox, the `_test` safety rule |
| `db/init/01-create-test-database.sql`, `compose.yaml` | PostgreSQL creates `taskapi_test` when its volume is first made |
| `pyproject.toml` | the dev dependencies (pytest, pytest-asyncio, pytest-cov, pytest-randomly, httpx), the pytest settings and the coverage rule (`--cov=app --cov-fail-under=85`) |

## How it works

- **The API is called in-process.** `httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test")` hands
  each request straight to the FastAPI object: no server, no port. Tests are `async def` and pytest-asyncio runs them
  (`asyncio_mode = "auto"`, so no marker); one event loop serves the whole run (`asyncio_default_*_loop_scope =
  "session"`), which lets the database engine be created once.
- **A test database of its own.** The suite works in `taskapi_test` on the same PostgreSQL as the demo data, never in
  `taskapi`. The URL is the application's own (same host, `DB_PORT` and user) with that database name, and
  `require_test_database` refuses any name that does not end in `_test`. `DATABASE_URL` and a `.env` file cannot
  redirect it. Compose creates the database when its volume is first made; the `engine` fixture also creates it if it is
  missing, so a volume made by lab 14 works too. Once per run the fixture applies the migrations with `alembic upgrade head`.
- **Every test is rolled back.** The `session` fixture opens a connection, begins an outer transaction that nobody
  commits, and binds an `AsyncSession` to it with `join_transaction_mode="create_savepoint"`. When the application (or a
  factory) calls `commit()`, only a savepoint is released; at the end of the test the outer transaction is rolled back and
  the database is empty again. So tests need no cleanup code, share nothing, and pass in any order (`pytest-randomly`
  shuffles them on every run and prints the seed; repeat a run with `uv run pytest -p randomly --randomly-seed=1234`).
- **The app's session is swapped, not the app.** `app.dependency_overrides[get_session]` yields the test's session, with the
  same commit-or-roll-back rule as the real one. A request that fails rolls back to the last savepoint: its own work, never
  the data the test made before it (the factories commit for that reason). The rate-limit store is replaced by a fresh one
  per test, `get_email_sender` by a `FakeEmailSender`, and `exports_dir` and `outbox_dir` by folders under `tmp_path`.
- **Background work uses the test's session too.** `services/exports.py` opens its own session from the module-level
  `SessionFactory`. The fixture rebinds that name for the test (`monkeypatch.setattr("app.services.exports.SessionFactory",
  ...)`, undone automatically afterwards) to a factory that hands out the test's session without closing it. That is the
  whole seam: the application code is untouched, and the export's status changes happen inside the rolled-back transaction.
- **Background tasks have finished when the call returns.** With `ASGITransport` the response is complete only when the app
  has returned, background tasks included. `POST /tasks/exports` answers 202 with `pending` (the body was made before the
  work began); the next `GET` already says `done`. No polling, no sleeping. (Under uvicorn it is different, see lab 14.)
- **`auth_client`, `other_client` and `admin_client` are three clients** with their own `Authorization` headers on the same
  app, so one test can act as two users at once. The token is made with `create_access_token`, no login request.
- **After a failed request, objects are expired.** A rollback marks every loaded object as stale, and reading
  `user.email` then would try to reload it in a place async SQLAlchemy cannot. Read what you need into a variable before the
  request, as `test_sixth_login_attempt_in_a_window_is_429` does.
- **Coverage.** `--cov=app --cov-fail-under=85` is in `addopts`, so `uv run pytest` fails below 85%. SQLAlchemy's async
  code runs in greenlets, which coverage only sees with `concurrency = ["greenlet", "thread"]`; without it the number is
  far too low. Two files are left out, each for a stated reason: `app/seed.py` (a command-line script for demo data) and
  `app/api/v1/demo.py` (local-only routes of lesson 5, not mounted when `ENVIRONMENT` is not `local`). Nothing else is
  excluded. Coverage tells you what the tests never ran, not that what they ran is correct.
- **Without tests this lab would be a list of promises.** Delete the owner check in `TaskRepository.get` and
  `test_user_cannot_read_another_users_task` fails: that is the bug lesson 12 was about, now caught in seconds.

## Start it

From this folder, copy the settings file (PowerShell: `Copy-Item .env.example .env`;
bash or zsh: `cp .env.example .env`). Then start the database and wait until it is healthy:

```
docker compose up -d --wait db
```

**Coming from lab 14 with its database volume?** The init script that creates `taskapi_test` only runs when a volume is
first made. The suite creates the database itself if it is missing, so it works either way; to get the same state a new
student gets, run `docker compose down -v` once (it deletes the demo data) and start again.

Run the tests (installs the dependencies the first time):

```
uv run pytest
```

The last lines show the coverage table and `Required test coverage of 85% reached`. More ways to run it:

```
uv run pytest tests/test_authorization.py --no-cov
uv run pytest -k "refresh" -v --no-cov
uv run pytest --cov-report=term-missing
uv run pytest --cov-report=html
```

`--no-cov` is needed when you run part of the suite: a part never reaches 85%. `term-missing` lists the lines no test ran;
`html` writes `htmlcov/index.html`. `-x` stops at the first failure, `-p no:randomly` keeps the files' own order.

To run the API itself (the tests do not need it), create the tables and the demo data, then start it:

```
uv run alembic upgrade head
uv run python -m app.seed
uv run uvicorn app.main:app --reload --no-proxy-headers
```

Without uv, use a virtual environment and pip (once): `python -m venv .venv`, activate it (PowerShell:
`.venv\Scripts\Activate.ps1`; bash or zsh: `source .venv/bin/activate`), then
`pip install -r requirements.txt pytest==9.2.0 pytest-asyncio==1.5.0 pytest-cov==7.1.0 pytest-randomly==5.1.0 httpx==0.29.0`
and run `pytest`. If port 5432 is already used on your machine, put `DB_PORT=5433` in `.env` before starting; compose, the
API and the tests all read it.

## See it working

- `uv run pytest`: about 130 passed, a coverage table, and a line like `Using --randomly-seed=...` at the top.
- Run it again: another seed, another order, the same result.
- Break something on purpose, for example delete `, Task.owner_id == self.owner_id` in `TaskRepository.get`
  (`app/repositories/tasks.py`): two tests in `test_authorization.py` fail, one of them with a `200` where a `404` was
  expected. Put it back.
- Look at the database the tests used: `docker compose exec db psql -U taskapi -d taskapi_test -c "select count(*) from users"`
  says `0`: every test was rolled back.

To run the repository's own check, from the repository root (it starts a database on a free port, runs this suite once as
it is and twice with fixed shuffles, counts the rows left in `taskapi_test` after each, and removes everything afterwards):

```
uv run --project checks pytest checks/test_lab_15.py -v
```

## Reset

Stop the server with Ctrl+C. To stop the database and keep the data: `docker compose down`.
To stop it and delete all stored data (the test database too, which compose then creates again):

```
docker compose down -v
docker compose up -d --wait db
```

If you broke the rollback on purpose (the run-sheet's first break-it) and rows were left in the test database, empty it with
`docker compose exec db psql -U taskapi -d taskapi_test -c "TRUNCATE users CASCADE"`.

## starter/

Everything in `tests/` that is not typed live. Copy it over the lab 14 folder before you start; it is not runnable until
`conftest.py` is finished.

| File | What it is |
|---|---|
| `starter/db/init/01-create-test-database.sql` | `CREATE DATABASE taskapi_test`, run by PostgreSQL when the volume is first made |
| `starter/tests/__init__.py`, `starter/tests/unit/__init__.py` | empty: make `tests` a package, so `from tests.factories import ...` works |
| `starter/tests/environment.py`, `starter/tests/database.py`, `starter/tests/fakes.py`, `starter/tests/factories.py` | test settings and the `_test` rule, database creation and migration, `FakeEmailSender`, `make_user` and `make_task` |
| `starter/tests/conftest.py` | the imports and the fixtures that are not the point of the lesson: `engine`, `user`, `other_user`, `admin_user`, `email_sender`, `client_for`, `other_client`, `admin_client` (the rollback `session`, the app wiring, `client` and `auth_client` are typed) |
| `starter/tests/test_health.py`, `test_isolation.py`, `test_auth.py`, `test_tasks_query.py`, `test_exports.py`, `test_errors.py` | whole test files, written like the ones typed live |
| `starter/tests/test_tasks_crud.py`, `starter/tests/test_authorization.py` | the same, without the create-task tests and the read-another-user's-task test that are typed live |
| `starter/tests/unit/test_security.py` | without `test_a_password_verifies_against_its_own_hash_only` |
| `starter/tests/unit/test_rate_limit.py`, `test_email.py`, `test_environment.py` | whole unit-test files |
