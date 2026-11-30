# Lesson 07: PostgreSQL and SQLAlchemy

## Outcome

The student can run PostgreSQL in a container with Docker Compose, connect an async SQLAlchemy engine and session to it, describe a table as a model class, and store and read tasks in the database so they survive a restart.

## Before recording

- Start folder: a copy of `labs/lab-06-pydantic-validation` (suggested name `task-api`; copy the folder, leave out `.venv`; `stopwatch.py` and the demo routes come along and are not used today). No starter files: the whole lab is typed. The reference end state is `labs/lab-07-postgres-sqlalchemy`; keep it open in a second window.
- Copy lab 7's `.env.example` over the start folder's `.env.example` (it gains one line, `DB_PORT=5432`), then copy it to `.env`.
- Typed by hand (about 132 non-blank lines, counted by `python tools/typed_lines.py 7`): `compose.yaml` (19), `app/api/v1/tasks.py` (31 changed or new), `app/models/task.py` (16), `app/main.py` (22), `app/config.py` (11), `app/schemas/task.py` (20), `app/db/session.py` (8), `app/db/base.py` (3), plus 2 dependency lines in `pyproject.toml` (made by `uv add`). `app/db/__init__.py` and `app/models/__init__.py` are empty files; `app/api/v1/deps.py` is deleted.
- Docker Desktop must be running. Pull the image beforehand so the recording does not wait for a download: `docker pull postgres:18`.
- Ports: 8000 and 5432 must be free (another local PostgreSQL on 5432 is the usual culprit). If 5432 is taken, put `DB_PORT=5433` in `.env`; compose and the app both read it.
- Reset: from the folder you recorded in, run `docker compose down -v` (it stops the container and deletes the database volume), then delete the folder. The volume is named after the folder (`task-api_db-data`), so if the folder is already gone, run `docker volume rm task-api_db-data`. Plain `docker compose down` keeps the data. Run the reset before every take so the table starts empty.
- On screen: editor, one terminal for the server, one for `docker compose` and `psql`, a browser tab at `http://127.0.0.1:8000/docs`.
- Rehearse the lab once on Windows (PowerShell) with Docker running, and run the finished lab's check: `uv run --project checks pytest checks/test_lab_07.py -v` from the repository root.

## Opening

- "Restart the server from lesson 6 and your tasks are gone. Time for a real database."
- Replay it: create a task, save any file, `GET /api/v1/tasks` is `[]` and ids start at 1 again. Every `--reload` was a small data-loss event.
- Today: PostgreSQL in a container, SQLAlchemy in the app, three routes on real storage. The pay-off is the last checkpoint: save, reload, and the tasks are still there.

## Concepts

- Memory versus database: the dictionary dies with the process, a database outlives it. Keyword: stateless API, state next door.
- PostgreSQL in a container: one Compose file, same database everywhere, image pinned (`postgres:18`). Credentials `taskapi` are dummy, local only.
- Healthcheck: running is not ready. `pg_isready`, and `up --wait` blocks until healthy.
- Named volume: data lives in the volume, not the container. `down` keeps it, `down -v` deletes it: our reset button.
- Port from the environment: `127.0.0.1:${DB_PORT:-5432}:5432` is host address, host port, container port: only this machine can connect. The app reads the same `DB_PORT`.
- Engine: the connection pool, built once, connects lazily. URL anatomy: `postgresql+asyncpg://user:password@host:port/database`.
- Session: one unit of work per request, handed out with `Depends`. Java analogy: Hibernate `Session`. `add()` stages, `commit()` saves. `expire_on_commit=False`: objects stay readable (async cannot reload them silently).
- Model versus schema: `Task` is a table, `TaskRead` is JSON. `Mapped[...]` and `mapped_column`; `from_attributes=True`. Java analogy: entity versus DTO.
- Column choices: status and priority as strings, not database enums (an enum change needs its own migration, and Pydantic guards the values). `timestamptz` with `server_default=now()`: the database clock stamps the row.
- `create_all` at start-up: creates missing tables only. A shortcut; lab 9 brings migrations.

## Lab walkthrough

Start in the copied lab 6 folder with `.env` in place, and the database not started yet. Each step ends with something visible. Saving a file reloads the server; once step 7 is done, saving no longer loses data.

1. Running first.
   - **Type:** `uv run uvicorn app.main:app --reload`, leave it running for the whole lab. In a second terminal stay in the same folder.
   - **Say:** "lesson 6's API, untouched; in memory."
   - **See:** `/docs` lists Health and Tasks. POST `{"title": "Before the database"}`: 201, id 1.
2. The database container.
   - **Type:** `compose.yaml`: service `db`, image `postgres:18`, the three `POSTGRES_*` variables (with a comment saying they are dummy), `ports` with `"127.0.0.1:${DB_PORT:-5432}:5432"` (loopback only), `volumes` with `db-data:/var/lib/postgresql`, the `healthcheck` (`pg_isready -U taskapi -d taskapi`, interval, timeout, retries) and a top-level `volumes: db-data:`. Then `docker compose up -d --wait db`.
   - **Say:** "running is not ready."
   - **See:** `docker compose ps` shows `db` as `healthy`. `docker compose exec db psql -U taskapi -d taskapi -c "\dt"` answers `Did not find any tables.`: a real, empty database. The volume path is `/var/lib/postgresql` for PostgreSQL 18 and later; older images used a `/data` subfolder.
3. Libraries and settings.
   - **Type:** `uv add "sqlalchemy[asyncio]" asyncpg`, then change both `>=` to `==` in `pyproject.toml`. In `app/config.py` add `db_port: int = 5432` and `database_url: str | None = None`, the imports `Self` and `model_validator`, and a `build_database_url` validator (`mode="after"`) that, when `database_url` is `None`, builds `postgresql+asyncpg://taskapi:taskapi@127.0.0.1:{self.db_port}/taskapi` and returns `self`.
   - **Say:** "one URL, built from the port."
   - **See:** `uv run python -c "from app.config import get_settings; print(get_settings().database_url)"` prints the URL ending in `:5432/taskapi`. The host is `127.0.0.1`, not `localhost`: on Windows `localhost` is tried as `::1` first, where Docker does not listen, and every new connection waits about two seconds (measured: 2.06 s against 0.01 s). The server is still up after the reload. Set `DATABASE_URL` yourself and it wins.
4. Engine and session.
   - **Type:** empty `app/db/__init__.py`; `app/db/base.py` with `class Base(DeclarativeBase): pass`; `app/db/session.py` with `engine = create_async_engine(get_settings().database_url)`, `SessionFactory = async_sessionmaker(engine, expire_on_commit=False)` and `get_session()`: an `async def` that opens `async with SessionFactory() as session` and `yield`s it.
   - **Say:** "the engine is the pool, built once."
   - **See:** `uv run python -c "from app.db.session import engine; print(engine.url)"` prints the URL with the password hidden as `***`: no connection was made yet. A session is one unit of work per request.
5. The model.
   - **Type:** empty `app/models/__init__.py`; `app/models/task.py`: the imports, `class Task(Base)` with `__tablename__ = "tasks"` and the columns `id` (`primary_key=True`), `title` (`String(200)`), `description` (`str | None`, `String(2000)`), `status` and `priority` (`String(20)`), `due_date` (`date | None`), and `created_at` and `updated_at` as `DateTime(timezone=True)` with `server_default=func.now()`; `updated_at` also gets `onupdate=func.now()`.
   - **Say:** "strings, not database enums, on purpose."
   - **See:** `uv run python -c "from app.models.task import Task; print(list(Task.__table__.columns.keys()))"` prints the eight column names. The annotation is the type; `| None` means nullable.
6. Create the table at start-up.
   - **Type:** in `tasks.py` add `from app.models.task import Task` (nothing uses it yet; importing the model is what registers the table on `Base`). In `main.py` add the `lifespan` function: `@asynccontextmanager`, `async with engine.begin() as connection`, `await connection.run_sync(Base.metadata.create_all)`, then `yield`, then `await engine.dispose()`; pass `lifespan=lifespan` to `FastAPI(...)`.
   - **Say:** "before the yield: start-up; after: shutdown."
   - **See:** the server reloads and says `Application startup complete`. `docker compose exec db psql -U taskapi -d taskapi -c "\d tasks"` lists the columns: `status` is `character varying(20)`, `created_at` is `timestamp with time zone` with default `now()`. `create_all` skips tables that exist; lab 9 swaps it for migrations.
7. POST writes a row.
   - **Type:** in `schemas/task.py` give `TaskRead` `model_config = ConfigDict(from_attributes=True)`. In `tasks.py` import `AsyncSession` and `get_session`, add `SessionDep = Annotated[AsyncSession, Depends(get_session)]`, and rewrite `create_task` as `async def` with `response`, `session: SessionDep` and `body: TaskCreate`: `task = Task(**body.model_dump())`, `session.add(task)`, `await session.commit()`, the `Location` header from `task.id`, `return task`. The old store and id parameters go.
   - **Say:** "`add` stages, `commit` saves."
   - **See:** in `/docs` POST `{"title": "First real task", "priority": "high"}`: 201, id 1, `created_at` filled in. `docker compose exec db psql -U taskapi -d taskapi -c "SELECT id, title, status, created_at FROM tasks"` shows the row. Save any file so the server reloads and run the same query: the row is still there. (`GET /api/v1/tasks` still reads the old dictionary and answers `[]`; next step.) We never set `id` or the timestamps: the database does. `from_attributes` states that `TaskRead` may be built from an object, not only a dict; FastAPI is lenient here, but `TaskRead.model_validate(task)` in your own code needs it.
8. GET reads rows.
   - **Type:** `from sqlalchemy import select` and `Path` from `fastapi`. Add `TaskId = Annotated[int, Path(ge=1, le=2_147_483_647)]` below `SessionDep`. Rewrite `list_tasks` as `async def` with `session: SessionDep`: `select(Task).order_by(Task.id)`, add `.where(Task.status == status)` when a status is given, `result = await session.scalars(statement)`, `return list(result)`. Rewrite `get_task` with `task_id: TaskId`: `await session.get(Task, task_id)`, a 404 `HTTPException` when it is `None`.
   - **Say:** "`select` builds the SQL, `await` runs it."
   - **See:** `GET /api/v1/tasks` lists the task from step 7, after a reload. `/api/v1/tasks/1` is found, `/api/v1/tasks/999` is 404, `/api/v1/tasks/99999999999` is 422. POST another task, save a file, `GET /api/v1/tasks` again: both are still there. This is the pay-off of the lesson. The id limit is the biggest number the column can hold; beyond it is a 422, not a crash.
9. Validate at the door.
   - **Type:** in `schemas/task.py`, above `TaskCreate`, `reject_unstorable_text(text)`: return `None` as it is; try `text.encode("utf-8")` and on `UnicodeEncodeError` raise `ValueError("must not contain invalid characters")` (`from None`); raise `ValueError("must not contain the NUL character")` when the text contains `\x00`; return the text. In `TaskCreate` and in `TaskUpdate` add `no_unstorable_characters`: `@field_validator("title", "description")`, `@classmethod`, returning `reject_unstorable_text(text)`. In `main.py` add `invalid_request(request, exc)` (with its two comment lines): it answers `Response(json.dumps({"detail": jsonable_encoder(exc.errors())}), status_code=422, media_type="application/json")`, with the imports `json`, `Request`, `Response`, `jsonable_encoder` and `RequestValidationError`, and register it in `create_app()` with `app.add_exception_handler(RequestValidationError, invalid_request)`.
   - **Say:** "validate at the door."
   - **See:** in `/docs` POST `{"title": "a\u0000b"}` (and `"a\ud800b"`) answers 422 naming `title`. Optional contrast: before typing the guard the same call is a 500 and the log shows the database error. PostgreSQL cannot store these characters, so the client hears 422, not 500. The handler is there because a 422 repeats the bad input, and a lone surrogate cannot be written as UTF-8; `json.dumps` escapes it. Lab 10 replaces this handler.
10. The rest waits for lab 8.
   - **Type:** `not_until_lab_8()` returning `HTTPException(status_code=501, detail="Not implemented until lab 8")`. In `replace_task`, `update_task` and `delete_task` make the function `async def`, change `task_id` to `TaskId`, drop the `store` parameter and replace the body with `raise not_until_lab_8()`. Delete `utc_now`, `find_task`, the unused imports, and the file `app/api/v1/deps.py`.
   - **Say:** "an honest 501 beats a silent dictionary write."
   - **See:** in `/docs` PUT `/api/v1/tasks/1` with `{"title": "x"}` answers 501 `{"detail": "Not implemented until lab 8"}`; the server is still up after `deps.py` is gone.
11. Check it.
   - **Type:** from the repository root, `uv run --project checks pytest checks/test_lab_07.py -v`.
   - **Say:** "the check reads the table directly."
   - **See:** all tests pass. The check starts its own database on a free port.

## Break it on purpose

- Start the app before the database is ready. In the second terminal run `docker compose down` (keeps the data), stop the server with Ctrl+C and start it again. Checkpoint: the output is a long traceback; scroll to the end: `ConnectionRefusedError` (on Windows `[WinError 1225]`, on Linux and macOS `Connect call failed ('127.0.0.1', 5432)`) and `Application startup failed. Exiting.` Say: "read it from the bottom: nothing is listening on the port. The code is fine, the database is not there." Fix: `docker compose up -d --wait db`, start the server, `GET /api/v1/tasks`: the tasks from before are back, because `down` keeps the volume.
- Forget the commit. In `create_task` replace `await session.commit()` with `await session.flush()` and save. POST `{"title": "Ghost"}`: 201 and an id (here 3), looking perfect. Then `GET /api/v1/tasks/3`: 404, and `SELECT id, title FROM tasks` in `psql` has no such row. Say: "`flush` sent the INSERT inside the transaction, `commit` makes it permanent; when the session closed without a commit it rolled back." Point at the next real POST: the id skips the burned number, ids are never given back. Put `await session.commit()` back; a POST now stays. (Deleting the line outright is a 500 instead: no INSERT was sent, so there is no id yet and the response model fails.)

## Recap and next lesson

- PostgreSQL runs in a container: one Compose file, a healthcheck, a named volume, `down -v` to reset.
- The async engine is built once, a session is one unit of work per request, and nothing is saved until `commit()`.
- A model class describes the table, a Pydantic schema describes the JSON; the data now survives every save and restart.
- Next: lesson 8, the rest of CRUD: replace, partial update and delete with transactions, and where the commit belongs.

## Timing

- Opening: 2 min
- Concepts: 7 min
- Lab walkthrough: 17 min
- Break it on purpose: 4 min
- Recap and next lesson: 2 min
