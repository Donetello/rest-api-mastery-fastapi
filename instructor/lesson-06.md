# Lesson 06: Data validation and serialisation with Pydantic

## Outcome

The student can describe a request and a response once as Pydantic models, so FastAPI rejects bad input with a 422 before the route runs, fills in defaults, shapes every response, and supports partial updates with `PATCH`.

## Before recording

- Start folder: a copy of `labs/lab-05-request-handling-async` (suggested name `task-api`; copy the folder, leave out `.venv`; `stopwatch.py` comes along and is not used today). The reference end state is `labs/lab-06-pydantic-validation`; keep it open in a second window.
- No starter files: the whole lab is typed.
- Typed by hand (about 84 non-blank lines, counted by `python tools/typed_lines.py 6`): `app/schemas/task.py` (62, new) and `app/api/v1/tasks.py` (22 changed or new lines). `app/schemas/__init__.py` is an empty file.
- Reset: delete the copied folder and copy lab 5 again; nothing else is stored. Restarting the server also empties the task list. Check that port 8000 is free.
- On screen: editor, one terminal for the server, a browser tab at `http://127.0.0.1:8000/docs`. Copy `.env.example` to `.env` first (lab 4 step 7).
- Every save under `--reload` empties the in-memory store and restarts ids at 1, so most checkpoints start by creating a task. Say it once; do not apologise for it each time.
- Rehearse the lab once on Windows (PowerShell), and run the finished lab's check: `uv run --project checks pytest checks/test_lab_06.py -v` from the repository root.

## Opening

- "Never trust the client. Pydantic is the bouncer at the door."
- Replay the end of lesson 5: post `{"title": 12345}` and `{"title": "x", "status": "banana"}`. Both are 201. The contract says otherwise; nothing enforces it.
- Today: describe the data once, and let a model check it going in and shape it going out.

## Concepts

- Validation is not optional: anything from outside the process (body, query, header) is untrusted. Check at the boundary, then the rest of the code can trust the types.
- Pydantic model: a class with typed fields; FastAPI reads the body into it. Java analogy: a DTO plus Bean Validation annotations, but one class does both jobs. Lesson 5's `task_fields` and hand-written title check go away.
- `Field(min_length=..., max_length=...)` for limits; a default makes a field optional; `str | None = None` means "may be null, defaults to null". Same limits as the contract.
- Enums: `StrEnum` gives a closed set of values. The 422 lists the allowed ones, `/docs` shows a dropdown, and the contract's `TaskStatus` and `TaskPriority` come for free.
- `ConfigDict(extra="forbid")`: unknown fields are an error, not silently ignored. Blocks a client from sending `id` or `created_at`.
- `@field_validator`: a custom rule for one field; raise `ValueError` and the client gets a 422 naming the field. Keep it a pure function (no database, no network). Two rules today: strip and reject blank titles; no due date in the past, in UTC.
- Input model versus output model: `TaskCreate` is what a client may send, `TaskRead` is what the server returns. One model for both is how ids, timestamps and internal fields leak or get forged.
- `response_model=TaskRead`: FastAPI filters and converts whatever the route returns, so fields outside the model never leave the server. `/docs` and the contract show it too.
- PUT replaces (missing fields go back to defaults); PATCH changes only what was sent. "Not sent" is not the same as `null`: `model_dump(exclude_unset=True)` keeps exactly what the client sent, `exclude_none` cannot tell them apart.
- A 422 here is FastAPI's default body: a `detail` list with `loc`, `msg`, `type`. Lesson 10 turns it into the problem-details format from the contract.

## Lab walkthrough

Start in the copied lab 5 folder with `.env` in place. Each step ends with something visible. After every save the server reloads, so the store is empty: create what a checkpoint needs.

1. Running first. Run `uv run uvicorn app.main:app --reload` and leave it running for the whole lab. Checkpoint: in `/docs` open `POST /api/v1/tasks` and send `{"title": 12345, "status": "banana"}`. It answers 201 and echoes both. Say: "this is what we fix."
2. The first model. Create the folder `app/schemas` with an empty `__init__.py`, and type `app/schemas/task.py`: imports (`date` from `datetime`, `StrEnum`, `BaseModel` and `Field` from `pydantic`), the two enums (`TaskStatus`: `todo`, `in_progress`, `done`; `TaskPriority`: `low`, `medium`, `high`, as `TODO = "todo"` and so on), and `TaskCreate` with `title: str = Field(min_length=1, max_length=200)`, `description: str | None = Field(default=None, max_length=2000)`, `status: TaskStatus = TaskStatus.TODO`, `priority: TaskPriority = TaskPriority.MEDIUM` and `due_date: date | None = None`. Nothing uses it yet, so nothing changes. Then in `tasks.py`: remove `Header` from the `fastapi` import, import `TaskCreate` from `app.schemas.task`, and in `create_task` replace the `body` and `x_request_source` parameters with the single `body: TaskCreate`. Change `**task_fields(body)` to `**body.model_dump()` and delete the two `source` lines. Say: "the type hint is the whole change; the header parameter was a teaching device and goes." Checkpoint: in `/docs` the POST now shows a `TaskCreate` example with the defaults. `{"title": 12345}` is 422 (`Input should be a valid string`), `{"title": "x", "status": "banana"}` is 422 listing the three allowed values, and `{"title": "x"}` is 201 with `status` `todo` and `priority` `medium`. `Schemas` at the bottom of `/docs` lists `TaskCreate`, `TaskStatus` and `TaskPriority`.
3. Strict input, clean title. In `task.py` import `ConfigDict` and `field_validator`. Above `TaskCreate` type `clean_title(title)`: strip it, raise `ValueError("title must not be blank")` if nothing is left, return it. In `TaskCreate` add `model_config = ConfigDict(extra="forbid")` at the top and, at the bottom, `strip_title` with `@field_validator("title")` and `@classmethod` that returns `clean_title(title)`. Say: "a validator is a function Pydantic calls after the type check; the value in is already a `str`." Checkpoint: POST `{"title": "   "}` is 422 with `title must not be blank`; `{"title": "  Write the lab  "}` is 201 and the title comes back as `Write the lab`; `{"title": "x", "id": 1}` and `{"title": "x", "color": "red"}` are 422 with `Extra inputs are not permitted`.
4. No due date in the past. Change the `datetime` import to `from datetime import UTC, date, datetime`. Add a second validator to `TaskCreate`, `due_date_not_in_past`, with `@field_validator("due_date")`: when the value is not `None` and is earlier than `datetime.now(UTC).date()`, raise `ValueError("due_date must not be in the past")`; return the value. Say: "UTC today, because the server has no idea where the client lives." Checkpoint: POST `{"title": "x", "due_date": "<yesterday>"}` is 422 with the message; `<today>` is 201.
5. Replace. At the end of `task.py` type `TaskReplace(TaskCreate)` with a one-line docstring (`"""Same fields and rules as TaskCreate; the route decides what happens to them."""`). In `tasks.py` import `TaskReplace`, delete `task_fields` (nothing calls it any more), type `body: TaskReplace` in `replace_task` and change `task_fields(body)` to `body.model_dump()`. Remove `Body` from the `fastapi` import. Say: "same rules, own name, so the contract and `/docs` can tell the operations apart." Checkpoint: create a task `{"title": "Old", "priority": "high", "description": "d"}`, then `PUT /api/v1/tasks/1` with `{"title": " "}` is 422; with `{"title": "New"}` is 200 and priority is back to `medium`, description `null`; with a past `due_date` is 422; id 999 is still 404.
6. Patch. In `task.py` type `TaskUpdate`: a docstring (`"""PATCH body: every field is optional, and "not sent" is different from null."""`), `extra="forbid"`, the five fields all optional (`title: str | None = Field(default=None, min_length=1, max_length=200)` and so on, `None` as the default), then `cannot_be_null`, a `@field_validator("title", "status", "priority")` that raises `ValueError("cannot be null; leave the field out to keep it")` for `None`, and the same `strip_title` validator again. In `tasks.py` import `TaskUpdate` and add `update_task` before `delete_task`: `@router.patch("/{task_id}")`, find the task, `task.update(body.model_dump(exclude_unset=True), updated_at=utc_now())`, return it. Say: "the default `None` only means nothing was sent; `exclude_unset` is how we tell." Checkpoint: create `{"title": "Old", "description": "keep", "priority": "high"}`. `PATCH /api/v1/tasks/1` with `{"title": "Renamed"}` changes only the title. `{"description": null}` clears the description and leaves the rest. `{"title": null}` and `{"status": null}` are 422 (`cannot be null`). Id 999 is 404.
7. The way out. In `task.py` type `TaskRead` at the end: `id: int`, `title: str`, `description: str | None`, `status: TaskStatus`, `priority: TaskPriority`, `due_date: date | None`, `created_at: datetime`, `updated_at: datetime`. In `tasks.py` import `TaskRead` and `TaskStatus`, change `utc_now()` to return `datetime.now(UTC).replace(microsecond=0)` (a real `datetime`, return type `datetime`), add `response_model=TaskRead` to the POST, GET one, PUT and PATCH decorators and `response_model=list[TaskRead]` to the list route, and change `status: str | None = None` in `list_tasks` to `status: TaskStatus | None = None`. Say: "the store still holds dictionaries; the response model turns each one into the answer." Checkpoint: create a task: the answer has exactly the eight `TaskRead` keys and timestamps ending in `Z`. `/api/v1/tasks?status=banana` is 422. In `/docs` the 200 responses now show a `TaskRead` schema, and `Schemas` lists `TaskCreate`, `TaskPriority`, `TaskRead`, `TaskReplace`, `TaskStatus`, `TaskUpdate`.
8. Check it. From the repository root: `uv run --project checks pytest checks/test_lab_06.py -v`. Checkpoint: all tests pass. Say: "the contract's four schemas now exist in code."

## Break it on purpose

- One model for everything. In `create_task` change `body: TaskCreate` to `body: TaskRead` and save. In `/docs` the POST now demands `id`, `created_at` and `updated_at`. Send `{"id": 99, "title": "forged", "description": null, "status": "done", "priority": "low", "due_date": null, "created_at": "2001-01-01T00:00:00Z", "updated_at": "2001-01-01T00:00:00Z"}`. Checkpoint: 201, and the answer says `"id": 99` while the `Location` header names the id the server handed out, not 99; `GET /api/v1/tasks` lists a task with id 99 that `GET /api/v1/tasks/99` cannot find. Say: "the client chose the id; one model for input and output hands clients the server's fields." Revert to `TaskCreate`. Then leak a field: in `create_task` add `task["internal_note"] = "flagged by ops"` before `store[task_id] = task`, save, and POST: the answer has no `internal_note`, because `response_model=TaskRead` filters it. Delete `response_model=TaskRead` from the POST decorator, save, POST again: `internal_note` is in the answer. Say: "the response model is a filter, not decoration." Put the decorator back and remove the `internal_note` line.
- Lose the difference between "not sent" and null. In `update_task` change `exclude_unset=True` to `exclude_none=True` and save. Create `{"title": "d", "description": "clear me"}`, then `PATCH` it with `{"description": null}`. Checkpoint: 200, but the description is still `clear me`. Say: "`exclude_none` drops every `null`, so a client can never clear a field." Change it back to `exclude_unset=True`; the same PATCH now clears it.

## Recap and next lesson

- Describe the data once as a model: types, limits, defaults and enums are checked before the route runs, and bad input is a 422 that names the field.
- Separate models for create, replace, update and read. The read model is the filter for every response.
- `PATCH` uses `exclude_unset=True`, so "not sent" and `null` mean different things.
- Next: lesson 7, a real database. The in-memory dictionary resets on every save; PostgreSQL does not.

## Timing

- Opening: 2 min
- Concepts: 8 min
- Lab walkthrough: 15 min
- Break it on purpose: 5 min
- Recap and next lesson: 2 min
