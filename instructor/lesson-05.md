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

## Concepts

- Request anatomy again: path, query string, headers, body. Each has its own FastAPI mechanism, all declared as function parameters. Same idea as `@PathVariable`, `@RequestParam`, `@RequestHeader`, `@RequestBody` in Spring, but the type hint does the work.
- Path parameter: `{task_id}` in the route plus `task_id: int` in the function. The hint converts and validates: `/tasks/abc` gives 422 before your code runs.
- Query parameter: any parameter not in the path. `status: str | None = None` means optional. Filtering belongs in the query string, not the path.
- Header parameter: `Header()`; underscores become dashes, so `x_request_source` reads `X-Request-Source`. Teaching device only; later labs drop it.
- Body as a plain `dict`: it works, and nothing checks it. Keep that in mind; lesson 6 pays it off.
- Status codes from the contract: 201 on create with a `Location` header, 200 on read and replace, 204 with no body on delete, 404 for an unknown id, 422 for input that is the wrong shape. `HTTPException` is how a route stops early with an error.
- Idempotency, briefly: PUT and DELETE twice leave the same state (the second DELETE is a 404, the state is the same); POST twice makes two tasks. PUT on an unknown id is 404 here, no create-by-PUT.
- Ids: a counter that only goes up. Never reuse a deleted id, or an old link points at somebody else's task.
- Dependency injection: `Depends(get_task_store)`. The route says what it needs, FastAPI supplies it. Java analogy: constructor injection, but per request and just a function. Why bother: in lab 7 the same parameter hands out a database session, and tests (lesson 15) swap it.
- `async def` versus `def`: a plain `def` route runs in a pool of worker threads, so a blocking call only holds up its own thread. An `async def` route runs on the one event loop thread and must hand control back with `await` whenever it waits. The demo shows the three cases side by side.
- The rule: inside `async def`, wait with `await` (`asyncio.sleep`, an async database driver, an async HTTP client). Never call a blocking function (`time.sleep`, `requests`, a sync database driver). It freezes the whole server, not just that request.
- When to choose which: calls an async library, use `async def`; calls blocking libraries, use plain `def`. CPU-heavy work is neither: it needs another process. Mention, do not teach.
- Honest note: the lab keeps tasks in a dict, so none of the task routes waits for anything and `def` is perfectly fine. The demo routes exist only to make waiting visible.
- Say early: `--reload` restarts the process on every save, and the store lives in the process. So the task list empties and ids start at 1 again after each save. It is a nuisance in this lab and the best argument for lesson 7: a database outlives the process.

## Lab walkthrough

Start in the copied lab 4 folder with `.env` in place. Each step ends with something visible.

1. Running first. Run `uv run uvicorn app.main:app --reload` and leave it running for the whole lab. Copy `stopwatch.py` in (a starter file). Checkpoint: `/api/v1/tasks` lists the two dummy tasks from lab 4, and `/docs` shows Health and Tasks. Say: "lab 4's skeleton, untouched; every save from here reloads."
2. The demo routes, `sync` and `async`. Type `app/api/v1/demo.py`: a router with prefix `/demo` and `include_in_schema=False`, then two routes. `GET /slow/sync` is a plain `def` that calls `time.sleep(1)` and returns `{"mode": "sync", "slept": "1 second"}`, with the comment `# a plain def: FastAPI runs it in a worker thread`. `GET /slow/async` is `async def`, awaits `asyncio.sleep(1)` and returns the same shape with `"async"`, with the comment `# waiting politely: the event loop serves others meanwhile`. Say: "same one-second wait, written two ways; the only differences are `async` and `await`." Then in `router.py` import `demo` and `get_settings`, and add `if get_settings().environment == "local":` with `api_router.include_router(demo.router)`. Say: "a debugging route never ships to production." Checkpoint: open `/api/v1/demo/slow/async`; one second later `{"mode": "async", ...}`; `/api/v1/demo/slow/sync` does the same. `/docs` does not list the demo paths.
3. The stopwatch, first half. In the second terminal run `python stopwatch.py async`, then `python stopwatch.py sync`. Checkpoint: both print about `1.0 s` (sync about `1.1 s`) for five requests. Say: "five requests, one second: the waiting overlapped." Ask: "why does the plain `def` work too?" Answer: FastAPI runs a `def` route in a worker thread, so five requests are five threads. Hold the third route for the break-it section.
4. The store, as a dependency. Type `app/api/v1/deps.py`: the `TaskStore` alias, the module-level `_store`, and `get_task_store()` returning it. Replace the contents of `tasks.py`: the imports, the router, and `list_tasks(store: Annotated[TaskStore, Depends(get_task_store)])` returning `list(store.values())`. The dummy `TASKS` dictionary goes. Say: "the route asks for a store; it does not know where it lives." Checkpoint: `/api/v1/tasks` answers `[]`. Say: "the server restarted when you saved, and a restart empties the store. Remember that, it comes back."
5. Create. In `deps.py` add `from itertools import count`, `_ids = count(1)` and `get_next_task_id()`. In `tasks.py` type, above the routes, `utc_now()` and `task_fields(body)` (title required, defaults for the rest, `HTTPException` 422 when the title is missing). Then `create_task`: `status_code=201`, the `response: Response`, the store, the id from `Depends(get_next_task_id)`, the body as `Annotated[dict[str, Any], Body()]`; build the task with `id`, the fields and both timestamps; store it; set `response.headers["Location"]`; return it. Checkpoint (the save reloaded the server, so the store is empty and ids restart at 1): in `/docs`, "Try it out" on `POST /api/v1/tasks` with `{"title": "Write the lab"}`: 201, a task with id 1 and the timestamps, and the `location: /api/v1/tasks/1` header. `GET /api/v1/tasks` now lists it. Post again: id 2.
6. A header parameter. Add `x_request_source: Annotated[str | None, Header()] = None` to `create_task`, and two lines that put it into the task as `source` when it is not `None`. Checkpoint (the save reloaded the server, so the earlier tasks are gone): `/docs` shows an `x-request-source` field on the POST. Send one with the value `cli`: the answer has id 1 and `"source": "cli"`; one without has no `source`. Say: "teaching only; the header carries nothing the contract needs."
7. Read one. Type `find_task(task_id, store)` (raises `HTTPException` 404) below `task_fields`, and `get_task` at the end of the file. Checkpoint: first open `/api/v1/tasks/1`: 404, because the save emptied the store again. Say: "this is the reload at work; lesson 7 fixes it with a database." Now `POST` a task in `/docs` (it gets id 1) and open `/api/v1/tasks/1` again: the task. `/api/v1/tasks/999` is 404 with `{"detail": "Task not found"}`; `/api/v1/tasks/abc` is 422 before our code runs. Say: "the `int` in the signature did that."
8. Filter with a query parameter. Add `status: str | None = None` to `list_tasks`; make it build `tasks = list(store.values())`, keep only the matching ones when `status` is given, and return `tasks`. Checkpoint (the store was emptied again): create one task with the default status and one with `"status": "done"`, then `/api/v1/tasks?status=done` lists only that one and `/api/v1/tasks` still lists both.
9. Replace and delete. Type `replace_task` (find the task, `task.update(task_fields(body), updated_at=utc_now())`, return it) and `delete_task` with `status_code=204` (find it, `del store[task_id]`). Checkpoint: the save emptied the store, so first `POST` a task with `{"title": "Old", "priority": "high"}` (id 1). Then `PUT /api/v1/tasks/1` with `{"title": "New title"}` answers 200, the title changes, `created_at` stays, priority is back to `medium`. `DELETE` answers 204 with no body, a second `DELETE` answers 404, and a new `POST` gets a higher id than the one deleted (here 2), never a reused one. `PUT` on id 999 is 404.
10. Check it. From the repository root: `uv run --project checks pytest checks/test_lab_05.py -v`. Checkpoint: all tests pass, including the three stopwatch tests. Say: "the stopwatch is now a test."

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
