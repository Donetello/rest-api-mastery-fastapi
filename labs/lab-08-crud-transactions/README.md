# Lab 8: CRUD operations and transaction management

Lab 7 stored tasks in PostgreSQL but could only create and read them; `PUT`, `PATCH` and
`DELETE` answered 501. This lab finishes the five task routes and decides where the
database transaction begins and ends: once per request, in one place, not in every route.

Docker Desktop (or Docker Engine with the Compose plugin) must be running.

## What it adds

| File | Purpose |
|---|---|
| `app/repositories/tasks.py` | `TaskRepository`: `list`, `get`, `create`, `replace`, `update`, `delete`. All the SQL for tasks lives here. It never commits: it calls `flush()` (send the SQL now, inside the transaction) so ids and timestamps exist, and `refresh()` after an update so the new `updated_at` is read back |
| `app/api/v1/deps.py` | `get_task_repository`, so routes depend on the repository and not on the session |
| `app/db/session.py` | `get_session` is now the unit of work: it commits when the route returns normally and rolls back and re-raises when the route raised |
| `app/api/v1/tasks.py` | `PUT` replaces every field (omitted ones go back to their defaults), `PATCH` changes only the fields that were sent, `DELETE` answers 204 with no body; an unknown id is 404 on all of them (one `get_task_or_404` dependency). Routes never call `commit()` |
| `app/api/v1/tasks.py` | `POST /api/v1/tasks/bulk`: creates a list of tasks, all or nothing, answers 201 with the created tasks. It is hidden from `/docs` and registered before `/{task_id}` so `bulk` is not read as an id |
| `starter/bulk_demo.py` | A small client for the hidden bulk route (the run-sheet copies it into the start folder): `python bulk_demo.py [fail_after]` |

Status codes follow the contract from lab 3: 200 for `PUT` and `PATCH`, 204 for `DELETE`, 404 for an unknown id, 422 for a bad body.

Worth knowing:

- `get_session` is used with `scope="function"` (see `deps.py`). Without it FastAPI would run the commit after the response has been sent, and a client could receive its 201 a moment before the row is committed.
- `?fail_after=N` on the bulk route is a teaching tool: after N rows have been added it raises an error, which is a 500 in this lab (lab 10 adds proper error responses). It is honoured only when `ENVIRONMENT=local`; anywhere else it is ignored.
- Because nothing is committed before the end of the request, the failed bulk request leaves no rows behind: the session is rolled back. Put a `commit()` inside the repository and the rows added before the failure would stay.
- `updated_at` is set by the database when an `UPDATE` really changes a row; a `PUT` or `PATCH` that sends the values already stored changes nothing, so `updated_at` stays too.
- `PATCH` cannot set `title`, `status` or `priority` to `null` (422), but can set `description` and `due_date` to `null` to clear them.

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

- <http://127.0.0.1:8000/docs>: create a task with `POST /api/v1/tasks` (give it a description and priority `high`), then `PUT /api/v1/tasks/{task_id}` with only `{"title": "Replaced"}`: the description is `null` and the priority is `medium` again, and `updated_at` is later than `created_at`.
- `PATCH` the same task with `{"status": "done"}`: only the status changes.
- `DELETE` it: 204 and an empty body; `GET` it again: 404.
- The bulk route is not in `/docs`. Use the demo client in `starter/` (run it from this folder): `uv run python starter/bulk_demo.py` answers 201 and three more tasks. Run `uv run python starter/bulk_demo.py 2`: the server answers 500 and the number of tasks does not change.
- Look at the table: `docker compose exec db psql -U taskapi -d taskapi -c "SELECT count(*) FROM tasks"`
- Break it yourself: in `TaskRepository.create` add `await self.session.commit()` after the `flush()`, save, and run `uv run python starter/bulk_demo.py 2` again: the request still fails, but two rows were kept. Remove the line again.

To run the check, from the repository root (it starts its own database on a free port and removes it afterwards):

```
uv run --project checks pytest checks/test_lab_08.py -v
```

## Reset

Stop the server with Ctrl+C. To stop the database and keep the tasks: `docker compose down`.
To stop it and delete all stored tasks (the reset command for this and every later lab):

```
docker compose down -v
```
