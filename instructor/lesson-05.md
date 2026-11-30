# Lesson 05: Request handling and async

## Outcome

The student can read input from the path, the query string, a header and the body, return the right status codes and headers for create, read, replace and delete, share state through a dependency, and explain with evidence when `async def` helps and when it hurts.

## Before recording

- Start folder: a copy of `labs/lab-04-app-architecture` (suggested name `task-api`; copy the folder, leave out `.venv`). The reference end state is `labs/lab-05-request-handling-async`; keep it open in a second window.
- Starter file: copy `labs/lab-05-request-handling-async/starter/stopwatch.py` into the project root. It is a 30-line standard-library script that fires five requests at the demo route at once and prints the total time. Not typed on camera.
- Typed by hand (about 89 non-blank lines, counted by `python tools/typed_lines.py 5`): `app/api/v1/demo.py` (16, comments included), `app/api/v1/deps.py` (9), `app/api/v1/tasks.py` (60, replacing the dummy tasks), and 4 lines in `app/api/v1/router.py`.
- Reset: delete the copied folder and copy lab 4 again; nothing else is stored. Restarting the server also empties the task list. Check that port 8000 is free.
- On screen: editor, one terminal for the server, a second terminal for the stopwatch, a browser tab at `http://127.0.0.1:8000/docs`. Copy `.env.example` to `.env` first (lab 4 step 7).
- Rehearse the lab once on Windows (PowerShell), and run the finished lab's check: `uv run --project checks pytest checks/test_lab_05.py -v` from the repository root.

## Opening

- "`async` does not make code fast. It makes waiting cheap. Let's prove it with a stopwatch."
- Hook: five users call a slow endpoint at the same moment. One server, one second of waiting each. How long until the last one answers? One second or five? Guess first, measure later.
- Today: the four places a request carries data, the status codes from the lab 3 contract, and the stopwatch.
- Say early: `--reload` restarts the process on every save and the store lives in the process, so the task list empties and ids start at 1 again after each save. It is a nuisance here and the best argument for lesson 7.

## Concepts

- Path, query, header and body are all function parameters. Keyword: `@PathVariable` in Spring, but the type hint does the work.
- Path parameter: `{task_id}` plus `task_id: int`; `/tasks/abc` is a 422 before our code runs. Keyword: the hint converts and validates.
- Query parameter: any parameter not in the path; filtering lives there. Keyword: `status: str | None = None`.
- Header parameter: `Header()`, underscores become dashes. Keyword: teaching device only.
- Body as a plain `dict`: it works and nothing checks it. Keyword: lesson 6 pays it off.
- Status codes from the contract: 201 plus `Location`, 200, 204, 404, 422; `HTTPException` stops a route early. Keyword: the contract.
- PUT and DELETE twice leave the same state; ids only go up, never reused. Keyword: no create-by-PUT.
- Dependency injection: `Depends(get_task_store)`. Keyword: constructor injection per request; lab 7's database session.
- `def` runs in a worker thread; `async def` runs on the one event loop and must `await` to wait. Keyword: never block the loop.
- Async library gets `async def`, blocking library gets `def`; CPU-heavy work needs another process. Keyword: the dict-based tasks are fine as `def`.

## Lab walkthrough

Start in the copied lab 4 folder with `.env` in place. Each step ends with something visible.

1. Running first.
   - **Type:** `uv run uvicorn app.main:app --reload`; leave it running for the whole lab. Copy `stopwatch.py` in (a starter file).
   - **Say:** "lab 4's skeleton, untouched."
   - **See:** `/api/v1/tasks` lists the two dummy tasks from lab 4 and `/docs` shows Health and Tasks; every save from here reloads.
2. The demo routes, `sync` and `async`.
   - **Type:** `app/api/v1/demo.py`: a router with prefix `/demo` and `include_in_schema=False`, then two routes. `GET /slow/sync` is a plain `def` that calls `time.sleep(1)` and returns `{"mode": "sync", "slept": "1 second"}`, with the comment `# a plain def: FastAPI runs it in a worker thread`. `GET /slow/async` is `async def`, awaits `asyncio.sleep(1)` and returns the same shape with `"async"`, with the comment `# waiting politely: the event loop serves others meanwhile`. Then in `router.py` import `demo` and `get_settings`, and add `if get_settings().environment == "local":` with `api_router.include_router(demo.router)`.
   - **Say:** "a debugging route never ships to production."
   - **See:** `/api/v1/demo/slow/async` answers `{"mode": "async", ...}` one second later and `/api/v1/demo/slow/sync` does the same; `/docs` does not list the demo paths.
3. The stopwatch, first half.
   - **Type:** in the second terminal `python stopwatch.py async`, then `python stopwatch.py sync`. Hold the third route for the break-it section.
   - **Say:** "five requests, one second."
   - **See:** both print about `1.0 s` (sync about `1.1 s`), because the waiting overlapped. Ask why the plain `def` works too: FastAPI runs it in a worker thread, so five requests are five threads.
4. The store, as a dependency.
   - **Type:** `app/api/v1/deps.py`: the `TaskStore` alias, the module-level `_store`, and `get_task_store()` returning it. Replace the contents of `tasks.py`: the imports, the router, and `list_tasks(store: Annotated[TaskStore, Depends(get_task_store)])` returning `list(store.values())`. The dummy `TASKS` dictionary goes.
   - **Say:** "the route asks for a store."
   - **See:** `/api/v1/tasks` answers `[]`: the server restarted when you saved and a restart empties the store. It comes back, remember it.
5. Create.
   - **Type:** in `deps.py` add `from itertools import count`, `_ids = count(1)` and `get_next_task_id()`. In `tasks.py` type, above the routes, `utc_now()` and `task_fields(body)` (title required, defaults for the rest, `HTTPException` 422 when the title is missing). Then `create_task`: `status_code=201`, the `response: Response`, the store, the id from `Depends(get_next_task_id)`, the body as `Annotated[dict[str, Any], Body()]`; build the task with `id`, the fields and both timestamps; store it; set `response.headers["Location"]`; return it.
   - **Say:** "created means 201 and a Location."
   - **See:** the save reloaded the server, so the store is empty and ids restart at 1: in `/docs`, "Try it out" on `POST /api/v1/tasks` with `{"title": "Write the lab"}` gives 201, a task with id 1 and the timestamps, and the `location: /api/v1/tasks/1` header. `GET /api/v1/tasks` lists it; post again: id 2.
6. A header parameter.
   - **Type:** add `x_request_source: Annotated[str | None, Header()] = None` to `create_task`, and two lines that put it into the task as `source` when it is not `None`.
   - **Say:** "teaching only; the contract needs none of it."
   - **See:** the earlier tasks are gone after the reload; `/docs` shows an `x-request-source` field on the POST. Send one with the value `cli`: the answer has id 1 and `"source": "cli"`; one without has no `source`.
7. Read one.
   - **Type:** `find_task(task_id, store)` (raises `HTTPException` 404) below `task_fields`, and `get_task` at the end of the file.
   - **Say:** "the `int` in the signature did that."
   - **See:** first `/api/v1/tasks/1` is 404, because the save emptied the store again (lesson 7 fixes it with a database). `POST` a task in `/docs` (id 1), then `/api/v1/tasks/1` shows it. `/api/v1/tasks/999` is 404 with `{"detail": "Task not found"}`; `/api/v1/tasks/abc` is 422 before our code runs.
8. Filter with a query parameter.
   - **Type:** add `status: str | None = None` to `list_tasks`; make it build `tasks = list(store.values())`, keep only the matching ones when `status` is given, and return `tasks`.
   - **Say:** "the query string filters the collection."
   - **See:** the store was emptied again: create one task with the default status and one with `"status": "done"`; `/api/v1/tasks?status=done` lists only that one and `/api/v1/tasks` still lists both.
9. Replace and delete.
   - **Type:** `replace_task` (find the task, `task.update(task_fields(body), updated_at=utc_now())`, return it) and `delete_task` with `status_code=204` (find it, `del store[task_id]`).
   - **Say:** "delete twice: the second is a 404."
   - **See:** the save emptied the store, so first `POST` `{"title": "Old", "priority": "high"}` (id 1). `PUT /api/v1/tasks/1` with `{"title": "New title"}` answers 200, the title changes, `created_at` stays, priority is back to `medium`. `DELETE` answers 204 with no body, a second `DELETE` answers 404, and a new `POST` gets a higher id (here 2), never a reused one. `PUT` on id 999 is 404.
10. Check it.
    - **Type:** from the repository root `uv run --project checks pytest checks/test_lab_05.py -v`.
    - **Say:** "the stopwatch is now a test."
    - **See:** all tests pass, including the three stopwatch tests.

## Break it on purpose

- Block the loop. At the end of `demo.py` add a third route, `GET /slow/blocking`: `async def slow_blocking()` that calls `time.sleep(1)` (no `await`) and returns `{"mode": "blocking", "slept": "1 second"}`, with the comment `# the mistake: blocks the event loop, so every other request waits`. Save. Run `python stopwatch.py blocking`. Checkpoint: about `5.1 s`, not 1. Run it again, and about a second after starting it run `curl.exe -s -o NUL -w "%{time_total}\n" http://127.0.0.1:8000/api/v1/health` from a third terminal (bash or zsh: `curl -s -o /dev/null -w "%{time_total}\n" ...`). Observed on rehearsal: the health check answers 200, but only after about 4.4 s, when the queued sleeps are done; while `python stopwatch.py async` runs it answers in about 0.03 s. Say: "same sleep, same wait; the only difference is that `time.sleep` never gave the loop back. Not five slow requests: one frozen server, and even the health check queues." Then run `python stopwatch.py sync` again: still about 1 s, because a plain `def` blocks only its own thread. Leave the `blocking` route in; it is the lesson's evidence and the route is local-only.
- Garbage is accepted. In `/docs` post `{"title": 12345}`: 201, and the title is a number. Post `{"title": "x", "status": "banana"}`: 201 again. Say: "our route trusts the client. The contract says title is a string and status is one of three values; nothing enforces it. Next lesson." Mention: a body with no title does get 422, only because we wrote that check by hand.

## Recap and next lesson

- Path, query, header and body are all function parameters; the type hints convert and the status codes follow the contract.
- `Depends` hands a route what it needs; the store today, a database session in lab 7.
- `async` makes waiting cheap only if you `await`; one blocking call inside `async def` freezes everything. Plain `def` runs in threads.
- Next: lesson 6, Pydantic: reject `title: 12345` and describe the task once, in a model.

## Timing

- Opening: 2 min
- Concepts: 9 min
- Lab walkthrough: 16 min
- Break it on purpose: 4 min
- Recap and next lesson: 2 min
