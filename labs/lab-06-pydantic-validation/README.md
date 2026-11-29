# Lab 6: Pydantic validation and serialisation

Lab 5's task API trusted whatever the client sent. This lab puts Pydantic models at the
door: every body is checked before the route runs, every response is shaped by a model on
the way out, and `PATCH` arrives. The model names, field names, enums, defaults and limits
follow the lab 3 contract (`TaskCreate`, `TaskReplace`, `TaskUpdate`, `TaskRead`);
`owner_id` and `completed_at` are in the contract too but arrive with lab 9.

Tasks are still held in memory, as plain dictionaries. The routes hand those dictionaries
to FastAPI and `response_model=TaskRead` turns them into the response, so only the fields
of `TaskRead` ever leave the server. Lab 7 swaps the dictionary for database rows without
touching the schemas.

## What it adds

| File | Purpose |
|---|---|
| `app/schemas/task.py` | `TaskStatus` and `TaskPriority` (string enums); `TaskCreate` (title 1-200 characters, description up to 2000, defaults `todo` and `medium`, `due_date`); `TaskReplace` (same fields and rules); `TaskUpdate` (every field optional); `TaskRead` (what the API returns) |
| `app/api/v1/tasks.py` | Bodies are now models, every route has a `response_model`, and the new `PATCH /tasks/{task_id}` changes only the fields the client sent |

Rules worth knowing:

- Unknown body fields are rejected (`extra="forbid"`): a client cannot send `id` or `created_at`.
- A title is stripped, and a title that is only whitespace is rejected.
- `due_date` may not be in the past on create and replace (today, in UTC, is fine). `PATCH` does not check it.
- `PUT` replaces: anything left out goes back to its default. `PATCH` changes only what is sent, using `model_dump(exclude_unset=True)`.
- In a `PATCH`, `"description": null` and `"due_date": null` clear the field. `null` for `title`, `status` or `priority` is a 422: a task always has those.
- `?status=` on the list is checked against the enum, so `?status=banana` is a 422.
- A failed validation answers 422 in FastAPI's default format (a `detail` list naming each field). Lab 10 changes that to problem details.
- The `X-Request-Source` header from lab 5 is gone; nothing reads it any more.

## Start it

From this folder, copy the settings file once (PowerShell: `Copy-Item .env.example .env`;
bash or zsh: `cp .env.example .env`), then:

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

## See it working

- <http://127.0.0.1:8000/docs>: under Schemas you now find `TaskCreate`, `TaskReplace`, `TaskUpdate`, `TaskRead`, `TaskStatus` and `TaskPriority`.
- `POST /api/v1/tasks` with `{"title": "  Write the lab  "}`: 201, and the title comes back as `Write the lab`.
- The same call with `{"title": 12345}`, `{"title": "   "}`, `{"title": "x", "status": "banana"}`, `{"title": "x", "color": "red"}` or a `due_date` of yesterday: each is a 422 that names the field.
- `PATCH /api/v1/tasks/1` with `{"description": null}` clears the description and leaves everything else as it was.
- `stopwatch.py` and the demo routes from lab 5 are unchanged.

To run the check, from the repository root:

```
uv run --project checks pytest checks/test_lab_06.py -v
```

## Reset

Stop the server with Ctrl+C. Tasks live only in memory, so restarting (including every `--reload` after a save) empties the list and starts ids at 1 again.
