# Lab 7: PostgreSQL and SQLAlchemy

Until now the tasks lived in a Python dictionary, so every save under `--reload` emptied
them. This lab moves three routes to a real database: PostgreSQL in a Docker container,
reached through SQLAlchemy 2 (async) and the `asyncpg` driver. The schemas from lab 6 do
not change, apart from the line that lets `TaskRead` read a database row and the guard against characters
PostgreSQL cannot store (a `NUL` or a lone surrogate in `title` or `description` is a 422, not a 500).

Docker Desktop (or Docker Engine with the Compose plugin) must be running.

## What it adds

| File | Purpose |
|---|---|
| `compose.yaml` | Service `db`: PostgreSQL 18 with a healthcheck, a named volume `db-data` and the port `127.0.0.1:${DB_PORT:-5432}:5432` (published on the loopback interface only, so the dummy credentials are not reachable from other machines). User, password and database are all `taskapi`: dummy credentials for local development, never for anything real |
| `app/config.py` | New settings `db_port` and `database_url`; when `DATABASE_URL` is not set, the URL is built from `DB_PORT` as `postgresql+asyncpg://taskapi:taskapi@127.0.0.1:<db_port>/taskapi` (`127.0.0.1`, not `localhost`: on Windows `localhost` is tried as `::1` first, where Docker does not listen, and every new connection waits about two seconds) |
| `app/db/base.py` | `Base`, the parent of every table class |
| `app/db/session.py` | The async `engine`, `SessionFactory` and `get_session()`, which hands one session to each request that asks for it |
| `app/models/task.py` | The `Task` table class: the lab 6 fields without `owner_id` and `completed_at` (they arrive in lab 9) |
| `app/main.py` | A start-up hook that creates missing tables with `Base.metadata.create_all` (lab 9 replaces it with migrations) |
| `app/api/v1/tasks.py` | `GET /tasks`, `POST /tasks` and `GET /tasks/{task_id}` read and write the database; `PUT`, `PATCH` and `DELETE` answer 501 until lab 8 |
| `app/schemas/task.py` | `TaskRead` gets `from_attributes=True`; titles and descriptions may not contain the NUL character or a lone surrogate, which PostgreSQL cannot store (a 422 instead of a 500); `app/main.py` has a small 422 handler that can print such input safely (lab 10 replaces it) |

The in-memory store, the id counter and `app/api/v1/deps.py` are gone.

Worth knowing:

- `status` and `priority` are plain `varchar` columns holding the enum values, not PostgreSQL enum types: changing an enum type later needs its own migration, and Pydantic already rejects other values.
- `created_at` and `updated_at` are `timestamptz` columns that the database fills in (`now()`); `updated_at` is also refreshed by SQLAlchemy on update, which lab 8 uses.
- `get_session()` only hands out a session. A route that writes must call `await session.commit()` itself; without it the change is rolled back when the request ends. Lab 8 moves that into one place.
- The tasks are stored in a Docker volume, so they survive saving a file, restarting the server and `docker compose down`.

## Start it

From this folder, copy the settings file once (PowerShell: `Copy-Item .env.example .env`;
bash or zsh: `cp .env.example .env`), start the database and wait until it is healthy:

```
docker compose up -d --wait db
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
uvicorn app.main:app --reload
```

If port 5432 is already used on your machine, put `DB_PORT=5433` in `.env` before starting;
both `docker compose` and the API read it.

## See it working

- <http://127.0.0.1:8000/docs>: `POST /api/v1/tasks` with `{"title": "First real task"}` answers 201 with an id and timestamps.
- `GET /api/v1/tasks` lists it. Save any file so the server reloads, and list again: the task is still there.
- Look at the table itself: `docker compose exec db psql -U taskapi -d taskapi -c "SELECT id, title, status, created_at FROM tasks"`
- `PUT`, `PATCH` and `DELETE` on `/api/v1/tasks/{task_id}` answer 501 `Not implemented until lab 8`.
- Stop the database (`docker compose stop db`) and start the API: it refuses to start with a `ConnectionRefusedError`. Start the database again with `docker compose up -d --wait db` first, then the API.

To run the check, from the repository root (it starts its own database on a free port and removes it afterwards):

```
uv run --project checks pytest checks/test_lab_07.py -v
```

## Reset

Stop the server with Ctrl+C. To stop the database and keep the tasks: `docker compose down`.
To stop it and delete all stored tasks (the reset command for this and every later lab):

```
docker compose down -v
```
