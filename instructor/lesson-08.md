# Lesson 08: CRUD operations and transaction management

## Outcome

The student can finish the five task routes on PostgreSQL (replace, partial update, delete), keep the SQL in a repository, and explain and set up one transaction per request: commit when the route succeeds, roll back when it fails, so a failed multi-row write leaves nothing behind.

## Before recording

- Start folder: a copy of `labs/lab-07-postgres-sqlalchemy` (suggested name `task-api`; copy the folder, leave out `.venv`). The reference end state is `labs/lab-08-crud-transactions`; keep it open in a second window. `.env.example` is identical in both labs: copy it to `.env`.
- Starter file, one: copy `labs/lab-08-crud-transactions/starter/bulk_demo.py` into the root of the start folder (next to `pyproject.toml`). It is a 37-line demo client for the hidden bulk route: `uv run python bulk_demo.py [fail_after]` posts three tasks to `/api/v1/tasks/bulk` and prints the status and how many tasks the API lists afterwards. It is not typed on camera; say what it does when you first run it.
- Typed by hand (91 non-blank lines, counted by `python tools/typed_lines.py 8`): `app/repositories/tasks.py` (36), `app/api/v1/tasks.py` (37 changed or new), `app/api/v1/deps.py` (11), `app/db/session.py` (7). `app/repositories/__init__.py` is an empty file. No new dependencies, nothing to install.
- Docker Desktop must be running; the image `postgres:18` is already pulled from lesson 7. Ports 8000 and 5432 must be free (or `DB_PORT=5433` in `.env`).
- Reset: from the folder you recorded in, run `docker compose down -v` (stops the container and deletes the volume), then delete the folder. Run it before every take so the table starts empty; the counts in the Break it section depend on it. Then `docker compose up -d --wait db`.
- On screen: editor, one terminal for the server, one for `docker compose exec db psql ...` and `bulk_demo.py`, a browser tab at `http://127.0.0.1:8000/docs`.
- Rehearse the lab once on Windows (PowerShell) with Docker running, and run the finished lab's check: `uv run --project checks pytest checks/test_lab_08.py -v` from the repository root.

## Opening

- "Two writes, one fails. What does your database look like now?"
- Let them guess: one row? none? Today we decide, and the answer is not luck: it is where the commit lives.
- Lesson 7 left three routes returning 501. Today: replace, patch, delete, plus a bulk create that can fail halfway.
- The pay-off: a request that fails leaves no trace (the Break it section shows the opposite first-hand).

## Concepts

- CRUD on the contract: five routes, codes from lesson 3. 200 for `PUT`/`PATCH`, 204 and no body for `DELETE`, 404 unknown id, 422 bad body.
- `PUT` replaces: every client field, omitted ones back to defaults. Keyword: replace, the whole resource.
- `PATCH` merges: only what was sent. Keyword: `exclude_unset`, "not sent" is not `null` (`null` clears a nullable field).
- Idempotent: repeat a `PUT` and nothing more changes; a second `DELETE` ends the same, but answers 404.
- Repository: the one place that knows SQL. Routes speak HTTP, the repository speaks database. Java analogy: DAO, Spring Data repository.
- Transaction: all or nothing. The "A" in ACID. Keyword: atomic.
- Unit of work: one transaction per request, commit at the boundary. Java analogy: `@Transactional` on the service method.
- `flush` versus `commit`: flush sends the SQL inside the transaction (ids and timestamps appear), commit makes it permanent. Keyword: flush early, commit once.
- `refresh`: after an `UPDATE` the database sets `updated_at`, the object still holds the old value; async cannot reload it silently. Read it back.
- Dependency with `yield`: code after the `yield` is the clean-up; an exception from the route is thrown in at the `yield`, which is where rollback goes. `scope="function"`: commit before the response leaves.

## Lab walkthrough

Start in the copied lab 7 folder, `.env` in place, `bulk_demo.py` copied in. Step 1 starts the server with `--reload`; every later step ends with a saved file that reloads it. Nothing is lost on reload: the data lives in PostgreSQL.

1. Running first.
   - **Type:** `docker compose up -d --wait db`, then `uv run uvicorn app.main:app --reload`; leave it running for the whole lab. In a second terminal stay in the same folder.
   - **Say:** "lesson 7's API: three routes work, three say 501."
   - **See:** in `/docs` POST `{"title": "Before lab 8", "priority": "high"}`: 201. PUT `/api/v1/tasks/1` with `{"title": "x"}`: 501 `Not implemented until lab 8`.
2. One transaction per request.
   - **Type:** in `app/db/session.py` give `get_session` a docstring (one line: "One unit of work per request: commit if the route finished, roll back if it raised.") and wrap the `yield`: `try:`, `yield session`, `await session.commit()`, `except Exception:`, `await session.rollback()`, `raise`. In `tasks.py`, in `create_task`, change `await session.commit()` to `await session.flush()`.
   - **Say:** "the commit moves to one place."
   - **See:** in `/docs` POST `{"title": "No commit in the route"}`: 201 with an id. `docker compose exec db psql -U taskapi -d taskapi -c "SELECT id, title FROM tasks"` shows the row: it was committed even though the route never said so. `flush` sends the INSERT now, so `task.id` exists; the commit comes at the end of the request.
3. The repository.
   - **Type:** in three parts.
     - The repository: empty `app/repositories/__init__.py`. `app/repositories/tasks.py`: the imports (`select`, `AsyncSession`, `Task`, `TaskCreate`, `TaskStatus`; the rest of the schema imports come with the steps that use them), `class TaskRepository` with a docstring ("All the SQL for tasks. It never commits: get_session does, once per request."), `__init__(self, session: AsyncSession)` storing `self.session`, then `list(status)` (the `select`/`where`/`scalars` code moves here from the route, returns `[*result]`), `get(task_id)` (`await self.session.get(Task, task_id)`) and `create(data)` (`Task(**data.model_dump())`, `add`, `await self.session.flush()`, return the task).
     - The dependencies: `app/api/v1/deps.py`: `SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]` with its two comment lines, `get_task_repository(session: SessionDep) -> TaskRepository`, and `TaskRepositoryDep = Annotated[TaskRepository, Depends(get_task_repository)]`.
     - The routes, in `tasks.py`: delete `SessionDep`, `select`, `AsyncSession` and `get_session`; import `TaskRepositoryDep` from `app.api.v1.deps`; add `get_task_or_404(task_id: TaskId, repository: TaskRepositoryDep) -> Task` (404 `HTTPException` when `repository.get` returns `None`) and `TaskDep = Annotated[Task, Depends(get_task_or_404)]`; rewrite `list_tasks` (`return await repository.list(status)`), `create_task` (`task = await repository.create(body)`, header, return) and `get_task(task: TaskDep)` (`return task`).
   - **Say:** "routes speak HTTP, the repository speaks SQL."
   - **See:** in `/docs` POST `{"title": "Via the repository", "priority": "low"}`: 201 with a `Location` header; `GET /api/v1/tasks` lists both tasks; `GET /api/v1/tasks/999` is 404; `PUT` is still 501. The same three routes as before, now through the repository. The repository never commits. `scope="function"` means the commit happens before the response is sent: a client holding a 201 can trust the row is there.
4. PUT replaces.
   - **Type:** in the repository import `TaskReplace`; add `replace(task, data)`: loop over `data.model_dump().items()` with `setattr(task, field, value)`, then `return await self.save(task)`; and `save(task)`: `await self.session.flush()`, `await self.session.refresh(task)`, return the task (each with its one-line comment). In `tasks.py` replace the body of `replace_task`: `task: TaskDep, repository: TaskRepositoryDep, body: TaskReplace`, `return await repository.replace(task, body)`.
   - **Say:** "`refresh` reads back what the database set."
   - **See:** POST `{"title": "Full", "description": "d", "priority": "high", "status": "in_progress"}`, then PUT it with only `{"title": "Replaced"}`: 200, description `null`, status `todo`, priority `medium`, and `updated_at` later than `created_at`. PUT `/api/v1/tasks/999999`: 404. PUT `{"status": "done"}` alone: 422, title is required. `model_dump()` has every field, defaults included: that is what replace means.
5. PATCH merges.
   - **Type:** in the repository import `TaskUpdate`; add `update(task, data)` above `save`: the same loop over `data.model_dump(exclude_unset=True).items()`, then `return await self.save(task)`. In `tasks.py` replace the body of `update_task` (`task: TaskDep, repository: TaskRepositoryDep, body: TaskUpdate`): `return await repository.update(task, body)`.
   - **Say:** "only what the client sent."
   - **See:** PATCH `{"status": "done"}` on a task with a description and priority `high`: only the status changes. PATCH `{"description": null}`: description is `null`. PATCH `{"title": null}`: 422. `exclude_unset`: not sent means keep; `null` means clear.
6. DELETE.
   - **Type:** in the repository add `delete(task)`: `await self.session.delete(task)`, `await self.session.flush()`. In `tasks.py` replace the body of `delete_task` (`task: TaskDep, repository: TaskRepositoryDep`): `await repository.delete(task)`. Delete `not_until_lab_8`: nothing returns 501 any more.
   - **Say:** "204 means done, nothing to say."
   - **See:** DELETE a task: 204 and an empty response body. GET it: 404. DELETE it again: 404. `SELECT count(*) FROM tasks` in `psql` dropped by one. A second delete is 404: same end state, honest answer.
7. Bulk create, all or nothing.
   - **Type:** in `tasks.py` import `Body` and `Query` from `fastapi` and `Settings, get_settings` from `app.config`. Between `create_task` and `get_task` add `create_tasks_bulk`, with the comment "Registered before "/{task_id}" so that "bulk" is never read as a task id.": `@router.post("/bulk", status_code=201, response_model=list[TaskRead], include_in_schema=False)`; parameters `repository: TaskRepositoryDep`, `settings: Annotated[Settings, Depends(get_settings)]`, `bodies: Annotated[list[TaskCreate], Body(max_length=100)]`, `fail_after: Annotated[int | None, Query(ge=1, le=100)] = None`; return type `list[Task]`. Body: `created: list[Task] = []`, a `for body in bodies:` loop that appends `await repository.create(body)` and then, when `settings.environment == "local" and fail_after == len(created)`, raises `RuntimeError(f"demo failure after {fail_after} rows")` (comment: a 500, on purpose); `return created`.
   - **Say:** "a teaching tool, hidden from `/docs`."
   - **See:** run `psql` `SELECT count(*) FROM tasks` and note the number (N). `uv run python bulk_demo.py`: `POST /tasks/bulk -> 201`, N+3 tasks. `uv run python bulk_demo.py 2`: `POST /tasks/bulk?fail_after=2 -> 500` and still N+3 tasks. The server terminal shows the `RuntimeError` traceback. Two rows were added to the session and not one survived: that is atomicity. `fail_after` only works when `ENVIRONMENT=local`. First match wins, so `/bulk` goes above `/{task_id}`.
8. Check it.
   - **Type:** from the repository root, `uv run --project checks pytest checks/test_lab_08.py -v`.
   - **Say:** "the check reads the table directly."
   - **See:** all tests pass. So it knows what is really stored.

## Break it on purpose

- Commit inside the repository. Write down the row count first (`SELECT count(*) FROM tasks`, call it N). In `TaskRepository.create` add `await self.session.commit()` right after `await self.session.flush()` and save (the "tidy" instinct: save every row as soon as it is created). Run `uv run python bulk_demo.py 2`. Checkpoint: the client still gets `-> 500`, but `tasks in the database` is N+2 and `psql` agrees: two of the three rows were committed before the failure. Say: "the error said the request failed, the database says half of it happened: a half-written bulk insert. Each commit made its row permanent; nothing is left to roll back."
- Move the commit to the request boundary. Delete the line you added: the repository goes back to flushing only, and `get_session` is the only place that commits. Run `uv run python bulk_demo.py 2` again. Checkpoint: `-> 500`, and the count does not move from N+2: the two rows from the broken run are still there (real data, delete them with `DELETE FROM tasks WHERE title LIKE 'Bulk task%'` if you want the table clean), and the new request added none. Say: "same failure, but the rollback at the end of the request took everything back. Atomic: all rows or none." Then `uv run python bulk_demo.py` once more: `-> 201`, three more rows: the success path commits them all.

## Recap and next lesson

- `PUT` replaces every field, `PATCH` changes only what was sent, `DELETE` is 204 with no body, an unknown id is always 404.
- The repository holds the SQL and never commits; `get_session` is the unit of work: commit on success, roll back on any exception.
- Commit inside the loop and a failure leaves half the work; commit once at the request boundary and it leaves none.
- Next: lesson 9, relations and migrations: tasks get an owner, a second table, and Alembic replaces `create_all`.

## Timing

- Opening: 2 min
- Concepts: 7 min
- Lab walkthrough: 16 min
- Break it on purpose: 6 min
- Recap and next lesson: 2 min
