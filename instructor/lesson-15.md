# Lesson 15: Automated API testing with pytest

## Outcome

The student can give an API its own test suite: pytest tests that call the FastAPI app in-process with `httpx`, a separate `taskapi_test` database, one rolled-back transaction per test so tests never see each other's data, fixtures for clients and users, parametrised validation tests, plain unit tests, and a coverage rule that fails the run below 85%. They have seen the suite catch the authorisation bug of lesson 12.

## Before recording

- Start folder: a copy of `labs/lab-14-background-tasks` (suggested name `task-api`; copy the folder, leave out `.venv` and `starter`; `.env.example` to `.env`). The reference end state is `labs/lab-15-testing-pytest`; keep it open in a second window. The application code does not change in this lab: everything new is under `tests/`, plus `pyproject.toml` and one line of `compose.yaml`.
- Twenty starter files, from `labs/lab-15-testing-pytest/starter/`, copied in before you start recording. Say what they are when you copy them; none is typed. Most of the suite is pre-written; the lesson is how it is wired. Some of these files cannot pass before `conftest.py` is finished: the steps below never run them before they can.
  - `db/init/01-create-test-database.sql`: one statement, `CREATE DATABASE taskapi_test`, which PostgreSQL runs when its volume is first made.
  - `tests/__init__.py` and `tests/unit/__init__.py`: empty; they make `tests` a package so `from tests.factories import ...` works.
  - `tests/environment.py`: the settings the tests run with (a fake `SECRET_KEY`, `ENVIRONMENT=test`, low rate limits, `taskapi_test` built from the application's own settings) and `require_test_database`, which refuses a database whose name does not end in `_test`.
  - `tests/database.py`: creates `taskapi_test` if it is missing (so an old volume works) and runs `alembic upgrade head` on it.
  - `tests/fakes.py`: `FakeEmailSender`, which keeps messages in a list.
  - `tests/factories.py`: `make_user(session, **overrides)` and `make_task(session, owner, **overrides)`.
  - `tests/conftest.py`: the imports and the fixtures that are not the point: `engine` (migrates once per run), `user`, `other_user`, `admin_user`, `email_sender`, `other_client` and `admin_client`. It lacks `session`, `app_under_test`, `client_for`, `client` and `auth_client`, which you type.
  - `tests/test_health.py`, `tests/test_isolation.py`, `tests/test_auth.py`, `tests/test_tasks_query.py`, `tests/test_exports.py`, `tests/test_errors.py`: whole test files. Health and two health-style checks; two tests that need the same row (they pass only with a rollback); register, login, refresh rotation and reuse, logout, admin; pagination, filters, sorting and the id tie-break; the export lifecycle; the shape of every problem document.
  - `tests/test_tasks_crud.py` and `tests/test_authorization.py`: the same kind of files, without the tests you type (create a task, read another user's task, reject bad input).
  - `tests/unit/test_security.py`: hashing and tokens (expired, tampered, unsigned), without the password test you type.
  - `tests/unit/test_rate_limit.py`, `tests/unit/test_email.py` and `tests/unit/test_environment.py`: the in-memory store driven by a clock the test moves by hand, the file outbox, the `_test` safety rule.
- Typed by hand: 113 lines on camera, none typed and then replaced; `python tools/typed_lines.py 15` counts the same 113. Per step: dependencies and pytest settings 18 (step 1), the unit test 4 (step 2), the compose line 1 (step 3), the rollback fixture 13 (step 4), the app and the first client 28 (step 5), the other fixtures 11 (step 6), the create-task test 10 (step 7), the authorisation test 7 (step 8), the parametrised test 21 (step 9), nothing in step 10. Step 5 is the largest: type it as one block.
- Docker Desktop must be running; the image `postgres:18` is already pulled. Port 5432 must be free (or `DB_PORT=5433` in `.env`). The API server is not started in this lab: the tests call the app in-process, and the test run is the loop.
- Reset: from the folder you recorded in, run `docker compose down -v` and delete the folder. Then, in a fresh copy of lab 14 with the starter files in place: `docker compose up -d --wait db`. The lab 14 database may already exist on your machine from an earlier recording: `docker compose down -v` once in step 3 makes the init script run, which is what the README tells students to do.
- On screen: editor with the folder tree open, one terminal. The terminal font large enough to read the dots and the coverage table.
- Rehearse the lab once on Windows (PowerShell) with Docker running, including both Break it items, then run the finished lab's check: `uv run --project checks pytest checks/test_lab_15.py -v` from the repository root (about a minute and a half: it runs the suite three times, once more with two fixed shuffles, and counts the rows left in `taskapi_test`).

## Opening

- "We've been testing by clicking around for fourteen lessons. One command replaces all of it."
- Count the clicks: register, log in, paste a token, create a task, try another user's task, and again after every change. Nobody does that fourteen times.
- The change that breaks something is never the one you are looking at. A suite looks at everything, every time, in seconds.
- Plan: install pytest, give the tests their own database, make every test roll back, call the API without a server, then write the tests that matter: create, authorisation, validation. End with the coverage number and break the API on purpose.

## Concepts

- A test is a function: `test_` in the name, plain `assert`, and pytest shows both sides when it fails. Java analogy: JUnit without the class and without `assertEquals`. Keyword: plain assert.
- Arrange, act, assert: set up data, make one call, check the result; a blank line between each part. Keyword: three parts.
- Fixture: a function a test asks for by parameter name; pytest builds it first. Code after `yield` runs afterwards, pass or fail. Java analogy: `@BeforeEach` and `@AfterEach`, but injected. Keyword: by name.
- Scope: `engine` once per run, `session` once per test. Wide scope for what is slow, narrow for what holds state. Keyword: scope.
- No server: `httpx.AsyncClient` with `ASGITransport(app=app)` hands the request straight to FastAPI. No port, no uvicorn, a test takes milliseconds. Keyword: in-process.
- Async tests: `pytest-asyncio` in auto mode, and one event loop for the whole run so the engine made once can be used by every test. Keyword: one loop.
- A database of their own: `taskapi_test` on the same server, built from the application's settings, and a hard stop if the name does not end in `_test`. Keyword: never the dev database.
- Isolation by rollback: an outer transaction that is never committed, the session joined to it with a savepoint; the app's `commit()` only releases the savepoint. Keyword: roll back, don't clean up.
- Swap, don't patch: `app.dependency_overrides[get_session]`, a fake e-mail sender, a fresh rate-limit store, `tmp_path` for files. For the background export, rebind the session factory it opens its own session from. Keyword: seam.
- `parametrize`: one test body, a table of inputs; each row is its own test. Keyword: table of cases.
- Random order and coverage: `pytest-randomly` shuffles every run, which finds hidden dependencies between tests; `--cov-fail-under=85` is a floor, not a goal. Keyword: signal, not score.

## Lab walkthrough

Start in the copied lab 14 folder with the twenty starter files in place and `.env` in place. Nothing needs to be running: every step ends with a pytest run. `--no-cov` appears on every run until step 10, because a part of the suite never reaches 85%. Only run what a step says: some starter files cannot pass until `conftest.py` is finished.

1. Dependencies and pytest settings (18 lines).
   - **Type:** run `uv add --dev pytest pytest-asyncio pytest-cov pytest-randomly httpx`. In `pyproject.toml` change each `>=` of the five new lines to `==`. At the bottom add `[tool.pytest.ini_options]` with `testpaths = ["tests"]`, `asyncio_mode = "auto"`, `asyncio_default_fixture_loop_scope = "session"`, `asyncio_default_test_loop_scope = "session"` and `addopts = "--cov=app --cov-fail-under=85"`, each with a comment, then `[tool.coverage.run]` with `concurrency = ["greenlet", "thread"]` (comment: SQLAlchemy runs async database calls inside greenlets) and `omit` listing `"app/seed.py"` and `"app/api/v1/demo.py"`, each with a comment (a script for demo data; local-only routes not mounted outside `local`).
   - **Say:** "settings, then tests."
   - **See:** `uv run pytest tests/unit/test_rate_limit.py --no-cov -q` prints five dots and `5 passed`. The rate-limit store was tested with a clock the test moves by hand; no database is running.
2. A unit test (4 lines).
   - **Type:** at the bottom of `tests/unit/test_security.py`, `def test_a_password_verifies_against_its_own_hash_only():` with `hashed = hash_password("Correct-horse-1")`, a blank line, `assert verify_password("Correct-horse-1", hashed)` and `assert not verify_password("correct-horse-1", hashed)`.
   - **Say:** "arrange, act, assert."
   - **See:** `uv run pytest tests/unit --no-cov` ends with `25 passed`: the new test, the starter's token tests (expired, tampered, unsigned) and the rest. Run it again: the order of the dots changed, which is `pytest-randomly`, and the header shows `Using --randomly-seed=` with a number.
3. A database for the tests (1 line).
   - **Type:** in `compose.yaml`, under `volumes:` of the `db` service, add `- ./db/init:/docker-entrypoint-initdb.d:ro` with a comment (creates `taskapi_test` on a fresh volume). Then, because that folder is only read when a volume is first made, run `docker compose down -v` and `docker compose up -d --wait db`.
   - **Say:** "a fresh volume reads it."
   - **See:** `docker compose exec db psql -U taskapi -c "\l"` lists `taskapi` and `taskapi_test`. The demo database is not touched by anything in this lesson.
4. The rollback fixture (13 lines).
   - **Type:** in `tests/conftest.py`, under `email_sender`, a `@pytest.fixture` `async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]` with a docstring (one test's session; everything it does, commits included, is undone when the test ends). Inside: `async with engine.connect() as connection:`, `outer = await connection.begin()` with a comment (the transaction nobody commits), `session = AsyncSession(` with `bind=connection`, `join_transaction_mode="create_savepoint"` with a comment (a commit releases a savepoint only) and `expire_on_commit=False`, then `yield session`, `await session.close()` and `await outer.rollback()`.
   - **Say:** "nobody commits the outer one."
   - **See:** `uv run pytest tests/test_isolation.py --no-cov` shows `2 passed` after a few seconds (the first run applies the migrations to `taskapi_test`). Both tests create the user `same@example.com`, a unique value; only a rollback lets the second one do it.
5. The app under test and the first client (28 lines).
   - **Type:** in `tests/conftest.py`, under `session`: `@pytest.fixture` `async def app_under_test(session: AsyncSession, email_sender: FakeEmailSender, monkeypatch: pytest.MonkeyPatch, tmp_path) -> AsyncIterator[FastAPI]` with a docstring (the real app, wired to this test's session, a fake mailer, fresh limits and tmp folders). Inside, a nested `async def get_test_session() -> AsyncIterator[AsyncSession]` with a comment (the same rule as the real `get_session`, on the test's session): `try:`, `yield session`, `await session.commit()`, `except Exception:`, `await session.rollback()`, `raise`. Then `app.dependency_overrides[get_session] = get_test_session`, `app.state.rate_limit_store = InMemoryStore()`, `yield app` and `app.dependency_overrides.clear()`. Below it a plain function `client_for(app: FastAPI, user: User | None = None) -> httpx.AsyncClient` with a docstring: `headers = {}`, `if user is not None:` a bearer header made with `create_access_token(user.id, user.role)`, and `return httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers=headers)`. Then the fixture `client(app_under_test: FastAPI) -> AsyncIterator[httpx.AsyncClient]` with `async with client_for(app_under_test) as client:` and `yield client`.
   - **Say:** "no server, no port."
   - **See:** `uv run pytest tests/test_health.py --no-cov` shows `2 passed`: the health route, and an unknown route answering 404. Say where the request went: straight into the app object.
6. The remaining wiring and the signed-in client (11 lines).
   - **Type:** in `app_under_test`, above the `get_session` override, a nested `@asynccontextmanager` `async def test_session_factory() -> AsyncIterator[AsyncSession]` that does `yield session` with a comment (the background export uses the test's session too, and never closes it). Below the `get_session` override add `app.dependency_overrides[get_email_sender] = lambda: email_sender`. Below the rate-limit store line add three `monkeypatch.setattr` calls: `"app.services.exports.SessionFactory"` to `test_session_factory`, and `get_settings()`'s `"exports_dir"` and `"outbox_dir"` to `str(tmp_path / "exports")` and `str(tmp_path / "outbox")`. Under `client`, the fixture `auth_client(app_under_test: FastAPI, user: User)` that does the same as `client` with `client_for(app_under_test, user)`.
   - **Say:** "swap the factory, not the code."
   - **See:** `uv run pytest --no-cov -q` ends with `122 passed` in about fifteen seconds: registration with its welcome e-mail, login, refresh rotation and reuse, the export lifecycle, pagination and sorting, problem documents. Nobody touched a server. Point at `test_export_lifecycle_from_pending_to_download` in `tests/test_exports.py`: the background task has finished before `post()` returns, so no polling.
7. A CRUD test (10 lines).
   - **Type:** at the bottom of `tests/test_tasks_crud.py`, `async def test_create_task_returns_201_and_location(auth_client: httpx.AsyncClient, user: User)`. Inside: `response = await auth_client.post(TASKS, json={...})` with a title, `"priority": "high"` and `"due_date": NEXT_MONTH` (a constant already at the top), a blank line, `assert response.status_code == 201`, `body = response.json()`, an assert that the `Location` header is `f"/api/v1/tasks/{body['id']}"`, an assert that the title matches, an assert that `body["owner_id"] == user.id`, and a last assert that a GET of the `Location` returns the same body.
   - **Say:** "the caller is the owner."
   - **See:** `uv run pytest tests/test_tasks_crud.py --no-cov -v -k "returns_201"` shows `test_create_task_returns_201_and_location PASSED`.
8. An authorisation test (7 lines).
   - **Type:** at the bottom of `tests/test_authorization.py`, `async def test_user_cannot_read_another_users_task(other_client: httpx.AsyncClient, session: AsyncSession, user: User)`: `task = await make_task(session, user, title="Private")`, a blank line, `response = await other_client.get(f"{TASKS}/{task.id}")`, a blank line, `assert response.status_code == 404` with a comment (not 403: the task is not even confirmed to exist) and `assert "Private" not in response.text`.
   - **Say:** "two users, one test."
   - **See:** `uv run pytest tests/test_authorization.py --no-cov -v` lists eight `PASSED`, this one last. The task belongs to `user`, the request comes from `other_user`: two clients in one test.
9. A parametrised validation test (21 lines).
   - **Type:** at the bottom of `tests/test_tasks_crud.py`, `@pytest.mark.parametrize(("body", "field"), [...])` with ten rows, each a request body and the field the 422 must name: `{}` and `title`; `{"title": ""}`, `{"title": "   "}`, `{"title": "x" * 201}` and `{"title": "null\x00byte"}` for `title`; `{"title": "ok", "status": "finished"}` for `status`; `"priority": "urgent"` for `priority`; `"due_date": "2000-01-01"` and `"due_date": "tomorrow"` for `due_date`; `{"title": "ok", "owner_id": 1}` for `owner_id`. Below it `async def test_create_task_rejects_bad_input(auth_client: httpx.AsyncClient, body: dict, field: str)`: `response = await auth_client.post(TASKS, json=body)`, a blank line, `assert response.status_code == 422` and an assert that the list of `error["field"]` in `response.json()["errors"]` is `[field]`.
   - **Say:** "one test, ten cases."
   - **See:** `uv run pytest tests/test_tasks_crud.py --no-cov -v -k "rejects_bad_input"` shows ten separate `PASSED` lines. Add an eleventh row to show that a case costs one line, then remove it.
10. Coverage.
   - **Type:** nothing. Run `uv run pytest`.
   - **Say:** "eighty-five or it fails."
   - **See:** `134 passed`, a table with one line per file, `TOTAL` at 98% and `Required test coverage of 85% reached. Total coverage: 97.67%`. Run it again: another seed, the same numbers. Run `uv run pytest --cov-report=term-missing` and point at a missing line: that is something no test ran. Then `docker compose exec db psql -U taskapi -d taskapi_test -c "select count(*) from users"` prints `0`: every test rolled back. Mention that `concurrency = ["greenlet", "thread"]` was needed; without it `app/services/auth.py` shows 52% although its tests ran, because coverage cannot follow SQLAlchemy's async code into its greenlets.

## Break it on purpose

- Remove the rollback. In `tests/conftest.py` delete the two lines `outer = await connection.begin()` and `await outer.rollback()` from `session`. Run `uv run pytest tests/test_isolation.py --no-cov -p no:randomly`. Say: "the second test inherits it." The first test passes, the second fails with `UniqueViolationError: duplicate key value violates unique constraint "users_email_key"` and `Key (email)=(same@example.com) already exists`: the first test's user was really committed. Put the two lines back, then empty the test database with `docker compose exec db psql -U taskapi -d taskapi_test -c "TRUNCATE users CASCADE"` (it cascades to tasks, refresh tokens and exports). Run the isolation tests again: `2 passed`.
- Bring back the lesson 12 bug. In `app/repositories/tasks.py`, in `get`, delete `, Task.owner_id == self.owner_id` so the statement is `select(Task).where(Task.id == task_id)`. Run `uv run pytest tests/test_authorization.py --no-cov -p no:randomly`. Say: "the test remembers for us." Two tests fail: `test_user_cannot_read_another_users_task` with `assert 200 == 404`, and `test_user_cannot_change_or_delete_another_users_task` with `(404, 404, 204) == (404, 404, 404)`: the delete answered 204 and removed nothing, because the delete statement still has its own owner filter. Put the text back and run `uv run pytest --no-cov -q` to see `134 passed`. The alternative to a suite is finding this by clicking, after it shipped.

## Recap and next lesson

- A suite is code that checks code: plain functions, plain `assert`, one command, seconds.
- Fixtures build what a test needs and clean up after it; wide scope for the slow, narrow for the stateful.
- A test database of its own, one rolled-back transaction per test: no cleanup code, any order.
- The app is called in-process; swap what reaches outside (session, e-mail, files), never the code under test.
- Next: lesson 16, OpenAPI and documentation: the contract from lab 3, checked against what the app really serves.

## Timing

- Opening: 2 min
- Concepts: 8 min
- Lab walkthrough: 15 min
- Break it on purpose: 4 min
- Recap and next lesson: 2 min
