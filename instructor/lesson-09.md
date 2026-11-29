# Lesson 09: Relational data modelling and database migrations

## Outcome

The student can model a one-to-many relationship (users own tasks) with a foreign key, a cascade rule and a unique constraint, turn database errors into 4xx answers instead of 500s, and change a live schema with Alembic migrations: generate, review, upgrade, downgrade, and spot drift.

## Before recording

- Start folder: a copy of `labs/lab-08-crud-transactions` (suggested name `task-api`; copy the folder, leave out `.venv`; `.env.example` to `.env`). The reference end state is `labs/lab-09-relations-migrations`; keep it open in a second window.
- Starter files, four. Keep them open or ready outside the start folder: they are copied in at the step that needs them, not before (`alembic init` refuses a `migrations/` folder that already exists). They are not typed on camera; say what each one is when you copy it. All paths are under `labs/lab-09-relations-migrations/starter/`:
  - `migrations/env.py`: the finished Alembic `env.py` (step 4). It is the async template with three edits: the database URL comes from `get_settings()`, `target_metadata = Base.metadata`, and `import app.models` so every table is registered.
  - `app/schemas/user.py`: `UserCreate` (email trimmed and lower-cased, name checked) and `UserRead` (step 6); the same kind of validators as lesson 6.
  - `app/repositories/users.py`: `UserRepository` with `get` and `create`, the same shape as `TaskRepository` (step 6).
  - `app/seed.py`: the demo data script, 60 lines (step 11).
- Typed by hand: the tool (`python tools/typed_lines.py 9`) counts 119 lines against the budget of 160. Of those, 31 are the bodies of the two generated migration files and 3 are `pyproject.toml` lines (two come from `uv add`; the `ruff` exclude is not typed). Per step: models 26 (step 2), imports 1 (step 3), users route and wiring 16 (step 6), 409 handling 6 (step 7), owner on tasks 11 (step 8), user's tasks 18 (step 9), `completed_at` 11 (step 10). `app/models/__init__.py` is three lines. New dependencies: `alembic` and `email-validator`, added with `uv add` in step 4.
- Docker Desktop must be running; the image `postgres:18` is already pulled. Ports 8000 and 5432 must be free (or `DB_PORT=5433` in `.env`).
- Reset: from the folder you recorded in, run `docker compose down -v` (stops the container and deletes the volume), then delete the folder. Do it before every take, and always before step 1: a lab 8 database already has a `tasks` table, and `0001` is a clean baseline that fails with `relation "tasks" already exists` on it. Then `docker compose up -d --wait db`.
- On screen: editor, one terminal for the server, one for `alembic` and `docker compose exec db psql -U taskapi -d taskapi -c "..."`, a browser tab at `http://127.0.0.1:8000/docs`.
- Rehearse the lab once on Windows (PowerShell) with Docker running, including both migrations, the downgrade and the seed, and run the finished lab's check: `uv run --project checks pytest checks/test_lab_09.py -v` from the repository root (about 1.5 minutes).

## Opening

- "`create_all` got us started. It cannot change a table that already holds data."
- Real projects change every month: a new column, a new table, a rule. Production has rows. You cannot "delete the volume".
- Today: tasks get an owner (a second table), and the schema moves under version control: Alembic.
- Pay-off: two migration files you can read, run forward, run backward, and a database you can rebuild from nothing in three commands.
- Two things will break on purpose at the end: a column that cannot be added, and a database someone edited by hand.

## Concepts

- One-to-many: one user, many tasks. The foreign key lives on the many side: `tasks.owner_id`. Keyword: foreign key.
- Referential integrity: the database refuses an orphan. An unknown owner is a client mistake (422), not a crash.
- `ON DELETE CASCADE`: the database deletes a user's tasks. Alternatives: restrict, set null. Keyword: cascade. `passive_deletes`: SQLAlchemy does not load them first.
- Unique constraint: the database is the judge. "Check, then insert" races; the constraint cannot. Emails lower-cased and trimmed: one person, one spelling. Keyword: 409.
- Index the foreign key: PostgreSQL indexes the primary key, not the foreign key. `ix_tasks_owner_id`.
- `relationship` and `back_populates`: two views of one foreign key. Async catch: no lazy loading, so do not read `task.owner` in a route; ask the repository.
- `create_all` makes missing tables, never alters an existing one. Keyword: create, not change.
- Migration: a versioned script with `upgrade` and `downgrade`. Alembic remembers where you are in the `alembic_version` table. Java analogy: Flyway, Liquibase.
- Autogenerate: compares the models with the database and drafts a migration. A draft, not a verdict: always read it (renames look like drop and add; a drop deletes data).
- Order of change: migrate first, then run the code that needs it. And a new `NOT NULL` column on a table with rows needs a value for those rows.

## Lab walkthrough

Start in the copied lab 8 folder, `.env` in place. Step 1 starts the server with `--reload`; later steps end with a saved file that reloads it, except where a step says to stop it (installing packages, rebuilding the database). Data lives in PostgreSQL, so a reload loses nothing. In the first steps the API is broken on purpose; each See says what you should see.

1. Running first.
   - **Type:** `docker compose down -v`, `docker compose up -d --wait db`, then `uv run uvicorn app.main:app --reload`; leave it running. Second terminal in the same folder.
   - **Say:** "lab 8's API. `create_all` made this table at start-up."
   - **See:** in `/docs` POST `{"title": "Before lab 9", "priority": "high"}`: 201, id 1. `docker compose exec db psql -U taskapi -d taskapi -c "\d tasks"` lists the columns: no owner.
2. Users and owners (26 lines).
   - **Type:** `app/models/user.py` (15 lines): imports (`datetime`, `TYPE_CHECKING`, `DateTime, String, func`, `Mapped, mapped_column, relationship`, `Base`), `if TYPE_CHECKING:` import of `Task`; `class User(Base)`: `__tablename__ = "users"`, `id`, `email` (`String(254)`, `unique=True`), `full_name` (`String(100)`), `created_at` (the same line as in `Task`), and `tasks: Mapped[list["Task"]] = relationship(back_populates="owner", passive_deletes=True)` with a one-line comment. `app/models/task.py` (8 lines): import `TYPE_CHECKING`, `ForeignKey` and `relationship`; the `if TYPE_CHECKING:` import of `User`; after `due_date` add `owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)`; at the bottom a one-line comment and `owner: Mapped["User"] = relationship(back_populates="tasks")`. `app/models/__init__.py` (3 lines): import `Task` and `User`, and `__all__ = ["Task", "User"]`.
   - **Say:** "two halves: a column in the database, an attribute on each class. Cascade is the database's rule. The `__init__` makes sure every table is registered."
   - **See:** the server reloads and `create_all` runs: `\dt` now lists `users` (a missing table, so it worked). `\d tasks` still has no `owner_id`, and `GET /api/v1/tasks` is a 500; the server terminal ends with `UndefinedColumnError: column tasks.owner_id does not exist`. "Created what was missing, changed nothing that existed."
3. Retire `create_all` (1 line).
   - **Type:** in `app/main.py` delete the `create_all` block in `lifespan` (the comment, `async with engine.begin()` and its body) and the `Base` import; `lifespan` keeps `yield` and `await engine.dispose()`. In `app/api/v1/tasks.py` delete the bulk route (its comment and `create_tasks_bulk`), the line `from app.config import Settings, get_settings`, and `Body`, `Query` from the `fastapi` import. Ctrl+C the server, `docker compose down -v`, `docker compose up -d --wait db`, start `uvicorn` again.
   - **Say:** "the app stops owning the schema. The bulk demo has served its lesson. Clean volume: a clean baseline."
   - **See:** the server starts. `GET /api/v1/tasks` is a 500 with `relation "tasks" does not exist` in the terminal, and `\dt` says `Did not find any tables.` Nobody creates the tables now: that is Alembic's job.
4. Alembic (0 lines).
   - **Type:** Ctrl+C the server, then `uv add alembic==1.20.1 email-validator==2.4.0` and `uv run alembic init -t async migrations`. Show the new tree: `alembic.ini`, `migrations/env.py`, `migrations/script.py.mako` (the template for new migration files) and the empty `migrations/versions/`. Copy `starter/migrations/env.py` over the generated `migrations/env.py` and open it at the three marked spots. Start the server again.
   - **Say:** "its own tool, its own entry point. `env.py` is where it learns about our app: where the database is, and what the tables should look like."
   - **See:** `uv run alembic current` runs without an error and prints `Context impl PostgresqlImpl` and no revision.
5. The first migration (0 lines typed, about 27 generated).
   - **Type:** `uv run alembic revision --autogenerate -m initial --rev-id 0001`. Open `migrations/versions/0001_initial.py`: two `create_table` calls, the foreign key with `ondelete='CASCADE'`, the unique constraint on `email`, `create_index`; `downgrade` undoes it in reverse order. Then `uv run alembic upgrade head`.
   - **Say:** "autogenerate compares models with the database and drafts. Read the draft, it is code you ship. `--rev-id` gives it a readable name."
   - **See:** `\dt` lists `alembic_version`, `tasks` and `users`; `uv run alembic current` prints `0001 (head)`; `GET /api/v1/tasks` is 200 with `[]`. (`completed_at` is not in the model yet.)
6. Users (16 lines).
   - **Type:** copy `starter/app/schemas/user.py` and `starter/app/repositories/users.py`; glance at both. `app/api/v1/deps.py` (4): import `UserRepository`, `get_user_repository(session: SessionDep) -> UserRepository`, `UserRepositoryDep = Annotated[UserRepository, Depends(get_user_repository)]`. `app/api/v1/users.py` (10): imports, the two-line comment (temporary and deliberately insecure; lessons 11 and 12 replace it), `router = APIRouter(prefix="/users", tags=["Users"])`, and `create_user` (`@router.post("", status_code=201, response_model=UserRead)`, `repository: UserRepositoryDep, body: UserCreate`, `return await repository.create(body)`). `app/api/v1/router.py` (2): import `users` and `include_router(users.router)`.
   - **Say:** "the same pattern as tasks. It is deliberately insecure: anyone can create users. Lesson 12 removes this."
   - **See:** POST `/api/v1/users` `{"email": "  Ada@Example.COM ", "full_name": "Ada Admin"}`: 201 and `"email": "ada@example.com"`. POST `{"email": "ada@example.com", "full_name": "Again"}`: a 500, and the terminal ends with `UniqueViolationError: duplicate key value violates unique constraint "users_email_key"`.
7. Duplicate email is a 409 (6 lines).
   - **Type:** in `users.py` import `HTTPException` and `IntegrityError` (from `sqlalchemy.exc`); in `create_user` wrap the return in `try:`, then `except IntegrityError:` (comment: the only constraint a new user can break is the unique email) and `raise HTTPException(status_code=409, detail="Email already registered") from None`.
   - **Say:** "the database is the judge: checking first would race. Catch it at the boundary; the session rolls back, nothing is written."
   - **See:** POST `{"email": "ADA@example.com", "full_name": "Again"}`: 409 `{"detail":"Email already registered"}`. `SELECT id, email FROM users` in `psql`: one row. A user created next gets id 3, not 2: a rejected insert still uses an id. Gaps are normal.
8. Tasks get an owner (11 lines).
   - **Type:** in `app/schemas/task.py` add `owner_id: int = Field(ge=1, le=2_147_483_647)` (with the same "largest integer" comment as `TaskId`) as the first field of `TaskCreate` (`TaskReplace` inherits it) and `owner_id: int` to `TaskRead` after `due_date`. Try it, then in `app/api/v1/tasks.py` import `IntegrityError` and wrap `repository.create(body)` in `create_task` and `repository.replace(task, body)` in `replace_task` the same way: `except IntegrityError:` and `raise HTTPException(status_code=422, detail="owner_id does not match any user") from None`.
   - **Say:** "an orphan task cannot exist: the foreign key says so. A client naming a user that is not there made a mistake: 422, not 500."
   - **See:** before the `try`: POST `{"title": "Ada task", "owner_id": 1, "status": "in_progress"}` is 201 and shows `owner_id`; `"owner_id": 999` is a 500 (`ForeignKeyViolationError`, `tasks_owner_id_fkey`). After: `"owner_id": 999` is 422 `owner_id does not match any user`, on POST and on PUT; PUT without `owner_id` is 422; PATCH with `owner_id` is 422: the owner is not changeable.
9. A user's tasks (18 lines).
   - **Type:** in `app/repositories/tasks.py` give `list` a second parameter `owner_id: int | None = None` and, after the status filter, `if owner_id is not None:` with `statement = statement.where(Task.owner_id == owner_id)`. In `users.py` import `Annotated`, `Path`, `TaskRepositoryDep`, `Task` and `TaskRead`; add `UserId = Annotated[int, Path(ge=1, le=2_147_483_647)]` and `list_user_tasks` (`@router.get("/{user_id}/tasks", response_model=list[TaskRead])`; parameters `user_id: UserId, users: UserRepositoryDep, tasks: TaskRepositoryDep`): 404 `User not found` when `users.get(user_id)` returns `None`, else `return await tasks.list(owner_id=user_id)`.
   - **Say:** "the relationship is on the models, but the route asks the repository: async cannot lazy-load `user.tasks` in the middle of a response."
   - **See:** POST a second user and a task for each (owners 1 and the new id). `GET /api/v1/users/1/tasks` shows only user 1's tasks; `/api/v1/users/999/tasks` is 404; `GET /api/v1/tasks` still lists everything.
10. `completed_at` and the second migration (11 lines typed, 4 generated).
   - **Type:** in `app/models/task.py`, after `due_date`, add `completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))`. Do not call the API yet. `uv run alembic revision --autogenerate -m "task completed at" --rev-id 0002`; open `0002_task_completed_at.py` (one `add_column`, nullable, and the matching `drop_column`); `uv run alembic upgrade head`. Then `completed_at: datetime | None` in `TaskRead` after `due_date`, and in `app/repositories/tasks.py`: `from datetime import UTC, datetime`, the function `track_completion(task)` above the class (docstring; `done` and no `completed_at` yet: set `datetime.now(UTC)`; not `done`: set `None`), and one call in `create` (before `add`) and one in `save` (before `flush`).
   - **Say:** "the model is ahead of the database until you migrate: migrate first, then ship the code that needs it. The server sets `completed_at`; the client cannot."
   - **See:** between the save and the upgrade `GET /api/v1/tasks` is a 500; after the upgrade it is 200. PATCH a task `{"status": "done"}`: `completed_at` is a timestamp; PATCH `{"status": "todo"}`: `null`. POST with `completed_at` in the body: 422. `uv run alembic downgrade -1`, then `\d tasks` has no `completed_at`; `uv run alembic upgrade head` brings it back.
11. Seed and rebuild.
   - **Type:** Ctrl+C the server, `docker compose down -v`, `docker compose up -d --wait db`, `uv run alembic upgrade head`. Copy `starter/app/seed.py` and glance at it (matched by email, and by owner and title). `uv run python -m app.seed`, twice. Start the server again.
   - **Say:** "the database rebuilt from nothing by its own history. The seed is safe to repeat: it looks before it inserts."
   - **See:** `SELECT u.email, count(t.id) FROM users u JOIN tasks t ON t.owner_id = u.id GROUP BY u.email ORDER BY 1` in `psql`: `admin@example.com` 2, `alice@example.com` 5, `bob@example.com` 5 (12 tasks, 3 users) after the second run as well. `GET /api/v1/users/1/tasks` lists Alice's five.
12. Check it.
   - **Type:** from the repository root, `uv run --project checks pytest checks/test_lab_09.py -v`.
   - **Say:** "the check runs the migrations itself, up, down and up again, and deletes a user in SQL to prove the cascade."
   - **See:** all 14 tests pass.

## Break it on purpose

- A `NOT NULL` column on a table that has rows. The database holds the 12 seeded tasks; stop the server first (the model is about to be ahead of the database). In `app/models/task.py` add `estimate_hours: Mapped[int] = mapped_column()` below `completed_at`. `uv run alembic revision --autogenerate -m "task estimate" --rev-id 0003`, open `0003_task_estimate.py`: `op.add_column('tasks', sa.Column('estimate_hours', sa.Integer(), nullable=False))`. Run `uv run alembic upgrade head`. Checkpoint: it fails, and the last lines of the traceback are `sqlalchemy.exc.IntegrityError: (sqlalchemy.dialects.postgresql.asyncpg.NotNullViolationError) column "estimate_hours" of relation "tasks" contains null values` and `[SQL: ALTER TABLE tasks ADD COLUMN estimate_hours INTEGER NOT NULL]`. `uv run alembic current` still says `0002 (head)`: PostgreSQL ran the migration in a transaction, so nothing half-applied. Say: "autogenerate wrote what the model says; it cannot know what to put in 12 existing rows. The draft was wrong for our data: that is why we read it."
  Fix: give the existing rows a value. In the migration change the line to `op.add_column('tasks', sa.Column('estimate_hours', sa.Integer(), nullable=False, server_default='8'))` and add `op.alter_column('tasks', 'estimate_hours', server_default=None)` below it (add with a default, then drop the default so the column ends up exactly like the model). `uv run alembic upgrade head` works; `SELECT estimate_hours, count(*) FROM tasks GROUP BY 1` gives `8 | 12`; `uv run alembic check` says `No new upgrade operations detected.` The other fix: make the column nullable (`Mapped[int | None]`), backfill, and tighten it in a later migration. Clean up: `uv run alembic downgrade 0002`, delete `0003_task_estimate.py`, remove the model line.
- A hand-edited database. In `psql` run `ALTER TABLE tasks ADD COLUMN notes text`. `uv run alembic check`. Checkpoint: it exits with an error: `FAILED: New upgrade operations detected: [('remove_column', None, 'tasks', Column('notes', TEXT(), table=<tasks>))]`. Run `uv run alembic revision --autogenerate -m drift` and open the file: `upgrade()` holds `op.drop_column('tasks', 'notes')`. Say: "autogenerate noticed that someone changed the database behind its back, and its draft would delete their column. Production drifts like this. The fix is a migration, never a hand edit; and never run a draft unread." Clean up: delete the `drift` file and run `ALTER TABLE tasks DROP COLUMN notes`; `uv run alembic check` is clean again.

## Recap and next lesson

- A foreign key and a cascade rule keep the data honest; the database, not the code, has the last word, and its refusals become 409 and 422, never 500.
- A migration is a reviewed, versioned script with an upgrade and a downgrade; `create_all` could only create, never change.
- Autogenerate drafts, you review: data in the table (`NOT NULL`) and hand edits (drift) are what it cannot see.
- Next: lesson 10, error handling: one consistent error format (RFC 9457 problem documents) instead of today's ad-hoc `detail` messages.

## Timing

- Opening: 2 min
- Concepts: 7 min
- Lab walkthrough: 17 min
- Break it on purpose: 5 min
- Recap and next lesson: 2 min
