# Lab 9: Relational data modelling and database migrations

Lab 8 stored tasks in one table and created it with `create_all` when the app started.
`create_all` can only create tables that are missing; it never changes a table that
already exists, and it cannot change one that holds data. This lab gives every task an
owner (a second table, `users`, and a foreign key) and hands the schema over to Alembic,
which changes the database step by step with versioned migration files.

Docker Desktop (or Docker Engine with the Compose plugin) must be running.

**Coming from lab 8?** Run `docker compose down -v` in the lab 8 folder first (or use a
fresh folder). The first migration is a clean baseline that creates `users` and `tasks`;
on a database where lab 8 already created `tasks` it stops with
`relation "tasks" already exists`.

## What it adds

| File | Purpose |
|---|---|
| `app/models/user.py` | `User`: `id`, `email` (unique), `full_name`, `created_at`, and `tasks`, the list of the user's tasks |
| `app/models/task.py` | `owner_id`, a foreign key to `users.id` with `ON DELETE CASCADE` (the database deletes a user's tasks with the user), `owner` (the other side of the relationship), and `completed_at` |
| `app/models/__init__.py` | Imports every model, so importing the package registers all tables on `Base` (Alembic needs that) |
| `alembic.ini`, `migrations/env.py` | Alembic, created with `alembic init -t async migrations`. `env.py` takes the database URL from the app's own settings and the tables from `Base.metadata` |
| `migrations/versions/0001_initial.py` | Creates `users` and `tasks`, with the foreign key and an index on `tasks.owner_id` |
| `migrations/versions/0002_task_completed_at.py` | Adds `tasks.completed_at`. Both files were produced with `alembic revision --autogenerate` and then reviewed |
| `app/schemas/user.py` | `UserCreate` (email trimmed and lower-cased) and `UserRead` |
| `app/repositories/users.py` | `UserRepository`: `get` and `create` |
| `app/api/v1/users.py` | `POST /api/v1/users` (201) and `GET /api/v1/users/{user_id}/tasks` (404 for an unknown user) |
| `app/repositories/tasks.py` | `list` can filter by owner; `completed_at` is set when a task becomes `done` and cleared when it leaves `done` |
| `app/api/v1/tasks.py` | An unknown `owner_id` is a 422 that names `owner_id`. The bulk demo route is gone |
| `app/seed.py` | `python -m app.seed`: three users and twelve tasks, safe to run again |
| `app/main.py` | `create_all` is gone: the app no longer touches the schema |
| `starter/` | Copies of `app/schemas/user.py`, `app/repositories/users.py`, `app/seed.py` and `migrations/env.py` that the run-sheet drops into the start folder, so they are not typed live |

Worth knowing:

- **This is temporary and deliberately insecure.** `POST /api/v1/users` lets anyone create a user, `owner_id` is simply written in the task body, and `GET /api/v1/users/{user_id}/tasks` shows anyone's tasks. Lessons 11 and 12 replace it with registration, login and permissions, and the owner will then come from the logged-in user.
- `owner_id` is required when creating or replacing a task, and cannot be changed with `PATCH`.
- Emails are stored trimmed and lower-cased, so `Ada@Example.com` and `ada@example.com` are the same person. The database's unique constraint is what really enforces it: a duplicate is a 409 with a short message. A task whose `owner_id` matches no user is a 422. Neither is a 500. The consistent error format arrives in lab 10.
- `completed_at` is set by the server and never accepted from the client (sending it is a 422).
- `User.tasks` and `Task.owner` are two views of one foreign key (`back_populates`). Do not read them inside a route: async SQLAlchemy cannot load them lazily on demand. The routes ask the repository for what they need.
- A failed insert still uses up an id from the sequence, so ids can have gaps (for example after a rejected duplicate email). That is normal.
- The database is migrated by you, not by the app: after pulling a change that adds a migration, run `uv run alembic upgrade head` before starting the API.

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

- Fill the database with demo data (run it twice: nothing is added the second time): `uv run python -m app.seed`
- <http://127.0.0.1:8000/docs>: `GET /api/v1/users/1/tasks` lists Alice's five tasks. `POST /api/v1/users` with `{"email": "  New.Person@Example.COM ", "full_name": "New Person"}` answers 201 with the address in lower case; send it again and it is a 409.
- `POST /api/v1/tasks` with `"owner_id": 999999` is a 422 that names `owner_id`. `PATCH` a task with `{"status": "done"}`: `completed_at` is filled in; `PATCH` it back to `todo` and it is `null` again.
- Look at the tables: `docker compose exec db psql -U taskapi -d taskapi -c "\d tasks"` shows the foreign key, the index and the `completed_at` column.
- Which migration is the database at? `uv run alembic current` prints `0002 (head)`. `uv run alembic history` lists both migrations.
- Go back and forward: `uv run alembic downgrade -1` removes `completed_at` again (the API will fail on tasks until you upgrade); `uv run alembic upgrade head` brings it back. `uv run alembic downgrade base` removes both tables.
- Does the database still match the models? `uv run alembic check` says `No new upgrade operations detected.` Change a table by hand (`ALTER TABLE tasks ADD COLUMN notes text`) and it reports the difference and exits with an error. Drop the column again.
- Make your own migration: add a column to `Task` in `app/models/task.py`, run `uv run alembic revision --autogenerate -m "describe the change"`, **read the new file in `migrations/versions/`**, then `uv run alembic upgrade head`. Autogenerate proposes; you decide. A new `NOT NULL` column without a default fails on a table that already has rows (`column "..." contains null values`); give it a `server_default`, or make it nullable first.

To run the check, from the repository root (it starts its own database on a free port, applies the migrations and removes everything afterwards):

```
uv run --project checks pytest checks/test_lab_09.py -v
```

## Reset

Stop the server with Ctrl+C. To stop the database and keep the data: `docker compose down`.
To stop it and delete all stored data (the reset command for this and every later lab), and
then build the tables again from the migrations:

```
docker compose down -v
docker compose up -d --wait db
uv run alembic upgrade head
```
