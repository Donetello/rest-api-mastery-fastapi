# Lab 14: background processing and asynchronous tasks

Until now every request did all of its work before it answered. Hashing a password is already slow;
sending an e-mail or building a report can take seconds or minutes, and nobody should stare at a
spinner for that. This lab moves two jobs out of the request: a welcome e-mail after registration,
and a CSV export of the caller's tasks that the client asks for, then polls.

Docker Desktop (or Docker Engine with the Compose plugin) must be running.

## What it adds

| File | Purpose |
|---|---|
| `app/services/email.py` | the `EmailSender` protocol, `OutboxEmailSender` (one JSON file per message, in `OUTBOX_DIR`), `get_email_sender()` and `send_welcome_email()`, which logs a failure and goes no further |
| `app/api/v1/auth.py` | `POST /auth/register` schedules the welcome e-mail with `BackgroundTasks`; the 201 never depends on it |
| `app/api/v1/exports.py` | `POST /tasks/exports` (202, `Location`), `GET /tasks/exports/{id}` and `GET /tasks/exports/{id}/download` (409 until the file exists); under the same per-user rate limit as `/tasks` |
| `app/services/exports.py` | `run_export`, the background function: opens its own session, sets `running`, builds the file, sets `done` or `failed` |
| `app/services/export_csv.py` | writes the tasks as CSV and neutralises spreadsheet formulas |
| `app/repositories/exports.py`, `app/models/task_export.py`, `app/schemas/export.py` | the `task_exports` table (owned by a user) and `ExportRepository(session, owner_id)`, scoped like `TaskRepository` |
| `app/repositories/tasks.py` | `TaskRepository.list_all()`: every task of the owner, not one page |
| `migrations/versions/0006_task_exports.py` | creates `task_exports` |
| `app/config.py`, `.env.example` | `OUTBOX_DIR` (`outbox`), `EXPORTS_DIR` (`exports`), `EXPORT_DELAY_SECONDS` (0) |

## How it works

- **A background task runs after the response.** `background.add_task(function, *arguments)` stores the call; FastAPI makes
  it when the response has been sent. The client has its answer; the work goes on in the same process.
- **The database session of the request is gone by then.** The session dependency commits and closes before the response is
  sent (`scope="function"`), so the `task_exports` row is committed before the background function starts. The
  function gets two plain numbers (`export.id`, `user.id`), never the request's session or its objects, and opens its
  own session from the session factory. It commits each status change itself, so a poll sees `running` while the work goes on.
- **An export is a resource.** `POST /api/v1/tasks/exports` creates it: `202 Accepted`, a `Location` header
  (`/api/v1/tasks/exports/7`) and a body with `status` `pending`. `GET` that URL until `status` is `done`; then
  `download_url` is `/api/v1/tasks/exports/7/download`. The statuses are `pending`, `running`, `done` and `failed`.
  Downloading before `done` is `409`, and so is downloading a `failed` export (the problem document says it failed).
- **Exports are owner-scoped.** Another user's export is a `404` on the status route and on the download route, like a
  task. The file holds only the caller's tasks, all of them, oldest first, with the header
  `id,title,description,status,priority,due_date,completed_at,created_at,updated_at`.
- **The file name is the export's id** (`exports/export-7.csv`), never anything the client sent. It is served as
  `text/csv; charset=utf-8` with `Content-Disposition: attachment; filename="tasks-export-7.csv"`.
- **Formulas.** A cell that starts with `=`, `+`, `-` or `@` is written with a single quote in front (`'=1+1`):
  a spreadsheet would run it as a formula otherwise, and a task title is typed by a user.
- **A failure never crashes the server.** If the background function raises (the folder cannot be written, say), it logs
  the exception, sets the export to `failed` and ends. The e-mail function does the same: a sender that raises is logged,
  and the registration was already answered with 201.
- **The e-mail goes to a file.** `OutboxEmailSender` writes `{"to", "subject", "body", "sent_at"}` as one JSON file per
  message into `OUTBOX_DIR`. It never contains a password or a token. Behind the `EmailSender` protocol a real SMTP or
  provider sender replaces it without touching the route.
- **`/tasks/exports` is registered before `/tasks/{task_id}`** in `router.py`: literal paths before parameter paths is the habit. Today the order changes nothing you can observe: `POST /tasks/exports` and the id routes (`/tasks/exports/7`) match the same either way. `GET /tasks/exports` with no id is not in the contract and answers 422 from `path.task_id` (the word `exports` read as a task id), whatever the order; adding a list route later is where the order starts to matter.
- **The limit of this design.** The work lives in the memory of one server process. Stop the server while an export
  runs and the export stays `running` for ever, because nothing remembers it was in flight; a second worker process cannot
  take over a job it never heard of; a job cannot be retried or scheduled for later. A task queue (a worker process, a broker
  such as Redis, retries) is what adds that. Lesson 14 shows both, and says where a queue is the better tool.
- **One quirk of uvicorn.** While a background function runs, the connection that carried its request is not given the next
  request: a client that reuses that connection (a Python `httpx.Client`, for example) waits for the background function to
  finish before its next call is answered. A new connection (every `curl` call) is served at once.

## Start it

From this folder, copy the settings file (PowerShell: `Copy-Item .env.example .env`;
bash or zsh: `cp .env.example .env`). Then start the database and wait until it is healthy:

```
docker compose up -d --wait db
```

create the tables, fill in the demo data:

```
uv run alembic upgrade head
uv run python -m app.seed
```

then start the API:

```
uv run uvicorn app.main:app --reload --no-proxy-headers
```

Coming from lab 13 with data you want to keep: copy this folder over your lab 13 folder and run
`uv run alembic upgrade head`.

Without uv, use a virtual environment and pip instead (once):

```
python -m venv .venv
```

Activate it (PowerShell: `.venv\Scripts\Activate.ps1`; bash or zsh: `source .venv/bin/activate`), then:

```
pip install -r requirements.txt
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --no-proxy-headers
```

If port 5432 is already used on your machine, put `DB_PORT=5433` in `.env` before starting;
both `docker compose` and the API read it. The server needs `--no-proxy-headers` for the per-IP login limit of lab 13.

## See it working

The seed users all have the password `Password123!`.

- **The welcome e-mail.** In <http://127.0.0.1:8000/docs> call `POST /api/v1/auth/register` with a new e-mail address:
  201. A moment later `outbox/` has a JSON file with `to`, `subject`, `body` and `sent_at`.
- **An export.** Put `EXPORT_DELAY_SECONDS=3` in `.env` (and restart the server) so there is time to watch. Log in with
  `curl -X POST http://127.0.0.1:8000/api/v1/auth/login -d "username=alice@example.com&password=Password123!"`, then
  (`curl.exe` in PowerShell):

  ```
  curl -i -X POST http://127.0.0.1:8000/api/v1/tasks/exports -H "Authorization: Bearer <access_token>"
  curl http://127.0.0.1:8000/api/v1/tasks/exports/1 -H "Authorization: Bearer <access_token>"
  curl -i http://127.0.0.1:8000/api/v1/tasks/exports/1/download -H "Authorization: Bearer <access_token>"
  ```

  The first answers `202` with `location: /api/v1/tasks/exports/1`. The second says `running` and later `done`, with a
  `download_url`. The third is `409` until the export is done and then the CSV, in `exports/export-1.csv` on disk.
  Use curl for the polling; see the quirk above.
- **A failing job.** Put `EXPORTS_DIR=README.md/exports` in `.env`, restart, ask for an export: it ends `failed`, the
  server log shows the exception, and the server keeps answering. The same trick with `OUTBOX_DIR=README.md/outbox` makes
  the e-mail fail: registration is still 201.

To run the check, from the repository root (it starts its own databases on free ports and removes everything afterwards;
it starts the lab five times, to try the failing outbox, the failing export folder, slow exports and a small rate limit):

```
uv run --project checks pytest checks/test_lab_14.py -v
```

## Reset

Stop the server with Ctrl+C. To stop the database and keep the data: `docker compose down`.
To stop it and delete all stored data, then build the tables and the demo data again:

```
docker compose down -v
docker compose up -d --wait db
uv run alembic upgrade head
uv run python -m app.seed
```

Delete the `exports/` and `outbox/` folders too if you want to start clean (git ignores both).

## starter/

| File | What it is |
|---|---|
| `starter/app/models/task_export.py`, `starter/app/models/__init__.py` | the `TaskExport` model (`id`, `owner_id` with `ON DELETE CASCADE`, `status`, `created_at`) and the line that registers it |
| `starter/migrations/versions/0006_task_exports.py` | the Alembic revision that creates `task_exports` (generated with `alembic revision --autogenerate`) |
| `starter/app/repositories/exports.py` | `ExportRepository(session, owner_id)`: `create`, `get` and `set_status`, every query for one owner |
| `starter/app/schemas/export.py` | `ExportStatus` and `ExportRead`, with `download_url` computed from the status |
| `starter/app/services/export_csv.py` | `write_csv` and the formula-neutralising `cell`; plain functions with no background work |
