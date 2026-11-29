# Lab 5: request handling and async

Lab 4's skeleton gets its first real endpoints: create, read, replace and delete tasks
held in memory, with path parameters, a query parameter, a header parameter and a
dependency. A small demo route then shows with a stopwatch what `async def` does and
does not change.

Bodies are plain dictionaries on purpose: nothing checks them yet. Lab 6 adds Pydantic.
The status codes and paths follow the lab 3 contract (`POST` 201 with `Location`,
`DELETE` 204, an unknown id 404, a path id that is not a number 422).

## What it adds

| File | Purpose |
|---|---|
| `app/api/v1/deps.py` | `get_task_store()` hands routes the in-memory dictionary of tasks; `get_next_task_id()` hands out ids from a counter, so a deleted id is never reused. Both are injected with `Depends` |
| `app/api/v1/tasks.py` | `GET /tasks` (optional `?status=`), `POST /tasks`, `GET`, `PUT` and `DELETE /tasks/{task_id}` |
| `app/api/v1/demo.py` | `GET /api/v1/demo/slow/sync`, `/slow/async` and `/slow/blocking`: three routes that sleep one second three different ways. Mounted only when `ENVIRONMENT=local`, and left out of `/docs` |
| `app/api/v1/router.py` | Mounts the demo router when the environment is `local` |
| `stopwatch.py` | Fires five requests at the demo route at once and prints the total time (plain Python, no extra install) |

Things worth knowing:

- Ids come from a counter that never goes backwards. `PUT` on an unknown id is 404 (no
  create-by-PUT). `created_at` and `updated_at` are set by the server in UTC.
- `POST /tasks` accepts an optional `X-Request-Source` header and, only when it is sent,
  stores it as a `source` field on the task. It exists purely to show a header parameter
  (`Header()`); later labs drop it.
- A task with `"title": 12345` or `"status": "banana"` is accepted. That is the point:
  lab 6 fixes it. A missing title, a body that is not a JSON object, or broken JSON is rejected with 422.
- `slow/sync` is a plain `def` route calling `time.sleep`: FastAPI runs it in a worker thread. `slow/async` is `async def` and awaits `asyncio.sleep`. `slow/blocking` is `async def` but calls `time.sleep`, the classic mistake that freezes the whole server.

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

- <http://127.0.0.1:8000/docs>: open `POST /api/v1/tasks`, "Try it out", send `{"title": "Write the lab"}`. The answer is 201 and has a `Location` header; then try `GET /api/v1/tasks`, `PUT` and `DELETE`.
- <http://127.0.0.1:8000/api/v1/tasks/abc> answers 422; `/api/v1/tasks/999` answers 404.
- <http://127.0.0.1:8000/api/v1/tasks?status=done> lists only the done tasks.
- The stopwatch, in a second terminal, with the server running:

  ```
  python stopwatch.py async
  python stopwatch.py sync
  python stopwatch.py blocking
  ```

  `async` and `sync` finish in about 1 second for all five requests; `blocking` takes about 5, because each request holds up the one behind it.

To run the check, from the repository root:

```
uv run --project checks pytest checks/test_lab_05.py -v
```

## Reset

Stop the server with Ctrl+C. Tasks live only in memory, so restarting (including every `--reload` after a save) empties the list and starts ids at 1 again.
