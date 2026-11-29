# FastAPI Course Instructor Repository Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a private repository holding the end state of all 20 labs of "REST API Mastery with FastAPI", an instructor run-sheet per lesson, a client-facing front page, and automated checks proving every lab works.

**Architecture:** One folder per lab under `labs/`; labs 4–20 are cumulative full copies of a Task Management API. A root `checks/` pytest project starts each lab from a clean temp copy on free ports and exercises what that lab added; GitHub Actions runs it per lab. Run-sheets live in `instructor/`, one per lesson, in a fixed eight-section format that a check enforces.

**Tech Stack:** Python 3.13, uv, FastAPI, Pydantic v2, pydantic-settings, async SQLAlchemy 2.0 + asyncpg, Alembic, PostgreSQL, PyJWT, pwdlib (Argon2), httpx, Redis (redis-py asyncio), pytest, ruff, Docker Compose, GitHub Actions, Postman/Newman.

**Spec:** `docs/superpowers/specs/2026-11-29-fastapi-course-repo-design.md`. Read it before starting any task.

## Global Constraints

- Python 3.13. Every dependency pinned to the current stable release at build time; check current docs for each library before using it rather than relying on memory. If a dependency lacks 3.13 support, fall back to 3.12 for all labs and record it in `docs/decisions.md`.
- Every lab from 4 on has `pyproject.toml`, `uv.lock`, and an exported pinned `requirements.txt` (`uv export --no-hashes -o requirements.txt`).
- No real secrets, ever. Each lab ships `.env.example` with obviously fake values; `.env` is git-ignored.
- No lab may call the public internet at run time (image and package downloads excepted).
- Commands in READMEs and run-sheets must work unchanged in PowerShell, bash and zsh. Where impossible, show both forms.
- All host ports come from env vars with defaults: `API_PORT` 8000, `DB_PORT` 5432, `REDIS_PORT` 6379, `NOTIFY_PORT` 8100.
- App code must be readable by someone who knows Java or C but little Python: no metaclasses, no decorator factories beyond FastAPI's own, type hints everywhere, one idea per function.
- API prefix `/api/v1`. Integer ids. Errors use `application/problem+json` (RFC 9457) from lab 10 on.
- Each video is 25–35 minutes: about 8–10 concepts, 15–20 live lab, 2 recap. **Typing budget:** the lines the instructor types live in one lab (lab end state minus previous lab plus `starter/`) must be at most 160, not counting `uv.lock`, `requirements.txt`, `README.md`, `.env.example`, generated migrations' boilerplate, or JSON exports. Anything over goes into that lab's `starter/` folder.
- Run-sheets are prompts and key phrases, never sentences to read aloud.
- Work happens on branch `build/course-labs`. Push after every task and confirm the Checks workflow is green before starting the next. Merging to `main` is the owner's decision at the end.
- Commit messages end with `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.

## Review Focus

1. **A port is already taken on the instructor's machine** (local PostgreSQL on 5432 is common). Expected: setting `DB_PORT` in `.env` is enough. Pinned in Task 1 (harness always uses random free ports, so every lab check exercises this).
2. **Fresh clone with no `.env`.** Expected: copying `.env.example` to `.env` is the only setup. Pinned in Task 1 (harness starts every lab from exactly that state).
3. **Windows line endings break files that run inside Linux containers** (shell scripts, Dockerfiles). Expected: they are always LF. Pinned in Task 1 (`test_repo_hygiene.py`).
4. **Stale Docker volume from an earlier take or an earlier lab.** Expected: migrations are safe to re-run and the reset command is documented. Pinned in Task 10 (`test_migrations_are_rerunnable`).
5. **Bad client input reaching the database or crashing the handler**: missing, expired, garbage or reused tokens; unknown ids; negative `limit`; unknown sort field. Expected: 401/404/422 as problem details, never 500. Pinned in Tasks 12 and 14.

## File Structure

```
.gitattributes  .gitignore  README.md
.github/workflows/checks.yml
docs/client-walkthrough.md  docs/decisions.md
checks/
  pyproject.toml  conftest.py  harness.py  helpers.py
  test_repo_hygiene.py  test_runsheets.py  test_typing_budget.py  test_front_page.py
  test_lab_01.py ... test_lab_20.py
tools/new_lab.py  tools/typed_lines.py
instructor/_template.md  recording-checklist.md  lesson-01.md ... lesson-20.md
labs/lab-NN-<topic>/   (names below)
```

Lab folder names: `lab-01-rest-fundamentals`, `lab-02-http`, `lab-03-contract-design`, `lab-04-app-architecture`, `lab-05-request-handling-async`, `lab-06-pydantic-validation`, `lab-07-postgres-sqlalchemy`, `lab-08-crud-transactions`, `lab-09-relations-migrations`, `lab-10-error-handling`, `lab-11-authentication-jwt`, `lab-12-authorization`, `lab-13-pagination-filtering-rate-limiting`, `lab-14-background-tasks`, `lab-15-testing-pytest`, `lab-16-openapi-docs`, `lab-17-external-api-integration`, `lab-18-docker-cicd-deploy`, `lab-19-caching-observability`, `lab-20-final-validation`.

App layout inside each lab from 4 on (files appear in the lab that introduces them):

```
lab.toml  README.md  pyproject.toml  uv.lock  requirements.txt  .env.example
compose.yaml (7+)  alembic.ini + migrations/ (9+)  Dockerfile (18+)  tests/ (15+)  starter/ (when needed)
app/
  main.py          create_app() -> FastAPI; module-level `app = create_app()`
  config.py        Settings(BaseSettings), get_settings()
  api/v1/          router.py, health.py, tasks.py, users.py, auth.py, admin.py, exports.py
  schemas/         task.py, user.py, auth.py, common.py
  db/              session.py (engine, get_session), base.py (Base)
  models/          task.py, user.py, refresh_token.py, task_export.py
  repositories/    tasks.py, users.py, refresh_tokens.py, exports.py
  services/        auth.py, email.py, exports.py, notifications.py
  core/            security.py, errors.py, rate_limit.py, cache.py, logging.py, middleware.py
  seed.py          `python -m app.seed`
```

## Standard Lab Cycle

Every lab task (Tasks 2–21) follows these steps; the task lists only what is specific to it.

- [ ] **A. Start the folder.** Labs 5–20: `python tools/new_lab.py <prev> <this>` then edit. Labs 1–4: create fresh.
- [ ] **B. Write `checks/test_lab_NN.py`** with the tests named in the task.
- [ ] **C. Run it and see it fail:** `uv run --project checks pytest checks/test_lab_NN.py -v`.
- [ ] **D. Implement** the lab's end state.
- [ ] **E. Run the check and see it pass.** Also re-run the previous lab's check.
- [ ] **F. Typing budget:** `python tools/typed_lines.py NN`. If over 160, move boilerplate into `starter/` until it passes. Then `uv run --project checks pytest checks/test_typing_budget.py -k "NN" -v`.
- [ ] **G. Write `labs/<this>/README.md`:** what this lab adds, the start command, how to see it working, the reset command (`docker compose down -v` from lab 7).
- [ ] **H. Write `instructor/lesson-NN.md`** from `instructor/_template.md`, using the Opening and Break-it items given in the task. Lab walkthrough steps must match the actual diff, in typing order, each with a checkpoint the student can see. "Before recording" names the start folder, any starter files to copy in (one line each on what they contain), the reset command, and a reminder to rehearse the lab once on Windows. Run `uv run --project checks pytest checks/test_runsheets.py -v`.
- [ ] **I. Add the row** for this lesson to the course map in `README.md`.
- [ ] **J. Commit and push**, then `gh run watch` until the Checks workflow is green.

---

### Task 1: Repository, check harness, run-sheet template, front page skeleton

**Files:**
- Create: `.gitattributes`, `.gitignore`, `README.md`, `.github/workflows/checks.yml`, `checks/pyproject.toml`, `checks/conftest.py`, `checks/harness.py`, `checks/helpers.py`, `checks/test_repo_hygiene.py`, `checks/test_runsheets.py`, `checks/test_typing_budget.py`, `checks/test_front_page.py`, `checks/test_harness_selfcheck.py`, `tools/new_lab.py`, `tools/typed_lines.py`, `instructor/_template.md`, `instructor/recording-checklist.md`, `docs/decisions.md`

**Interfaces:**
- Produces, in `checks/harness.py`:
  - `REPO: Path`
  - `lab_dir(n: int) -> Path`: resolves `labs/lab-NN-*`; raises `LookupError` if absent.
  - `existing_labs() -> list[int]`
  - `running_lab(n: int, *, overlay_starter_of: int | None = None) -> ContextManager[str]`: yields the base URL `http://127.0.0.1:<port>`. Copies the lab to a temp dir (skipping `.venv`, `__pycache__`, `starter`), copies `.env.example` to `.env`, sets `API_PORT`, `DB_PORT`, `REDIS_PORT`, `NOTIFY_PORT` to free ports, starts it according to `lab.toml`, waits up to 90 s for the health path to return 200, and on exit stops the process and runs `docker compose down -v` if a compose file exists. With `overlay_starter_of=N` it copies lab `n`, then overlays `labs/lab-N-*/starter/` on top.
  - `run_in_lab(n: int, args: list[str]) -> subprocess.CompletedProcess`: runs a command in a fresh temp copy with the same env (used for lab test suites).
- Produces `lab.toml` format (one per lab folder):
  ```toml
  [check]
  mode = "script"            # "script" | "uvicorn" | "compose"
  command = ["python", "server.py"]   # script mode only; receives PORT via API_PORT env
  services = ["db"]          # uvicorn mode: compose services to bring up first (may be empty)
  migrate = false            # uvicorn mode: run `uv run alembic upgrade head` before starting
  health = "/health"
  ```
  `uvicorn` mode runs `uv run uvicorn app.main:app --port $API_PORT`. `compose` mode runs `docker compose up -d --build --wait`.
- Produces, in `checks/conftest.py`: module-scoped fixture `api` returning `httpx.Client(base_url=...)` for the lab number in the test module's `LAB` constant.
- Produces `tools/new_lab.py <from_n> <to_folder_name>` (copies a lab, skipping `.venv`, `__pycache__`, `starter`) and `tools/typed_lines.py <n>` (prints the count defined in Global Constraints; exit code 1 if over 160).
- Produces `instructor/_template.md` with exactly these `##` headings in order: `Outcome`, `Before recording`, `Opening`, `Concepts`, `Lab walkthrough`, `Break it on purpose`, `Recap and next lesson`, `Timing`.

- [ ] **Step 1:** Install uv (`python -m pip install --user uv` or the official installer) and confirm `uv --version`. Docker, the GitHub CLI (signed in, `repo` and `workflow` scopes) and Python 3.13.3 are already present on this machine.
- [ ] **Step 2:** `git switch -c build/course-labs`. Write `.gitattributes` (`* text=auto`, and `eol=lf` for `*.sh`, `Dockerfile`, `*.yaml`, `*.yml`, `*.toml`, `*.py`, `*.md`) and `.gitignore` (`.env`, `.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.ruff_cache/`, `exports/`, `outbox/`).
- [ ] **Step 3: Write the failing repo-wide tests.**

```python
# checks/test_repo_hygiene.py
def test_no_env_file_is_tracked():          # `git ls-files` has no path whose name is exactly ".env"
def test_container_files_use_lf():           # every tracked *.sh, Dockerfile, *.yaml has no b"\r\n"
def test_every_lab_has_env_example_or_is_design_lab():  # labs >= 4 contain .env.example

# checks/test_runsheets.py
HEADINGS = ["Outcome", "Before recording", "Opening", "Concepts", "Lab walkthrough",
            "Break it on purpose", "Recap and next lesson", "Timing"]
def test_each_runsheet_has_the_eight_sections_in_order():   # for every instructor/lesson-*.md
def test_each_existing_lab_has_a_runsheet():                 # lab N exists -> lesson-NN.md exists
def test_runsheet_names_an_existing_start_folder():          # "Before recording" mentions a labs/ path that exists (labs >= 5)
def test_timing_totals_between_25_and_35_minutes():          # Timing section lines "- <name>: <int> min" sum to 25..35
def test_runsheet_names_every_starter_file():                # each file under labs/<lab>/starter/ appears in the run-sheet

# checks/test_typing_budget.py
@pytest.mark.parametrize("n", [n for n in existing_labs() if n >= 4])
def test_lab_fits_typing_budget(n):          # tools/typed_lines.py n exits 0
@pytest.mark.parametrize("n", [n for n in existing_labs() if (lab_dir(n) / "starter").is_dir()])
def test_previous_lab_plus_starter_still_starts(n):
    # with running_lab(n - 1, overlay_starter_of=n) as url: GET health == 200

# checks/test_front_page.py
def test_course_map_links_resolve():         # every relative link in README.md points at an existing path
def test_course_map_has_a_row_per_existing_lab():

# checks/test_harness_selfcheck.py
def test_running_lab_starts_a_script_lab_on_a_free_port(tmp_path):
    # builds a throwaway lab folder with lab.toml mode="script" and a 10-line stdlib server,
    # monkeypatches harness.lab_dir, asserts GET health == 200 and the port is not 8000
def test_running_lab_copies_env_example(tmp_path):   # the temp copy contains .env equal to .env.example
```

- [ ] **Step 4:** Run `uv run --project checks pytest checks -v`; expect failures for missing harness and tools.
- [ ] **Step 5:** Implement `harness.py`, `conftest.py`, `tools/new_lab.py`, `tools/typed_lines.py`. `helpers.py` starts empty apart from `def problem(resp) -> dict` which asserts `content-type` starts with `application/problem+json` and returns the JSON.
- [ ] **Step 6:** Write `instructor/_template.md` (headings above, with a one-line italic hint under each) and `instructor/recording-checklist.md` (editor and terminal font at least 18 pt, 1920×1080 capture, notifications off, `docker compose down -v` in the start folder, Docker Desktop running, browser profile with no extensions, Postman signed out of personal workspaces, rehearse the lab once on this Windows machine before recording).
- [ ] **Step 7:** Write `README.md` skeleton: one paragraph of what this is, an empty course map table with columns `#`, `Lesson`, `Lab folder`, `Run-sheet`, `What gets built`, a checks badge, and the note that the lab split is adjustable to the client's content. Write `docs/decisions.md` by copying the spec's section 7 table.
- [ ] **Step 8:** Write `.github/workflows/checks.yml`: triggers on push to any branch; `concurrency` cancels superseded runs; job `repo` runs the four repo-wide test files; job `list` outputs `existing_labs()` as JSON; job `labs` is a `fail-fast: false` matrix over that list running `uv run --project checks pytest checks/test_lab_$(printf %02d N).py -v` on `ubuntu-latest`.
- [ ] **Step 9:** Run `uv run --project checks pytest checks -v`; expect all pass (parametrised lab tests collect nothing yet).
- [ ] **Step 10:** Commit. Create the repository and push:

```bash
gh repo create rest-api-mastery-fastapi --private --source . --remote origin
git push -u origin build/course-labs
gh run watch
```
Expected: repository visibility `PRIVATE` (`gh repo view --json visibility`), Checks run green.

---

### Task 2: Lab 1, REST fundamentals

**Files:** Create `labs/lab-01-rest-fundamentals/{lab.toml,README.md,server.py,worksheet.md,lab-01.postman_collection.json}`, `checks/test_lab_01.py`, `instructor/lesson-01.md`

**Interfaces:** Produces a standard-library-only bookstore API (`python server.py`, port from `API_PORT`): `GET /health`, `GET/POST /books`, `GET/PUT/DELETE /books/{id}`, and one deliberately un-RESTful endpoint `POST /getBookById` for students to critique.

Checks:
```python
LAB = 1
def test_list_books_returns_200_and_json_array(api)
def test_create_book_returns_201_with_location_header(api)   # Location == /books/<new id>
def test_unknown_book_returns_404(api)
def test_delete_returns_204_then_404(api)
def test_unrestful_endpoint_exists_for_the_exercise(api)      # POST /getBookById {"id":1} -> 200
def test_postman_collection_is_valid_v2_1_json()
```
`worksheet.md`: a table of the seven endpoints to classify against the REST constraints and Richardson maturity levels, with blank answer cells. Answers go only in the run-sheet.

Run-sheet: **Opening:** "Every app on your phone is talking to an API right now; by lesson 20 you'll have built one you could put your name on." **Break it:** call `POST /getBookById` and ask why it works but is wrong; send `DELETE` twice and discuss idempotency.

---

### Task 3: Lab 2, HTTP

**Files:** Create `labs/lab-02-http/{lab.toml,README.md,server.py,requests.http}`, `checks/test_lab_02.py`, `instructor/lesson-02.md`

**Interfaces:** Standard-library server built up live, resource `/notes`.

Checks:
```python
LAB = 2
def test_post_returns_201_location_and_body(api)
def test_accept_text_plain_returns_text(api)            # content negotiation: Accept: text/plain -> text/plain
def test_unsupported_accept_returns_406(api)
def test_wrong_method_returns_405_with_allow_header(api)   # PATCH /notes -> 405, Allow lists GET, POST
def test_etag_and_conditional_get_returns_304(api)
def test_malformed_json_returns_400(api)
def test_head_returns_headers_without_body(api)
```
Run-sheet: **Opening:** "Before any framework, let's read what actually goes over the wire." **Break it:** send invalid JSON and watch the server crash with a 500, then fix it to return 400; forget `Content-Length` and watch curl hang.

---

### Task 4: Lab 3, contract design

**Files:** Create `labs/lab-03-contract-design/{README.md,openapi.yaml,design-notes.md,lab.toml}`, `checks/test_lab_03.py`, `instructor/lesson-03.md`. `lab.toml` uses `mode = "script"` with a one-line static file server so the harness contract holds; the checks read the file directly.

**Interfaces:** Produces the contract every later lab targets. OpenAPI 3.1, server `/api/v1`. Operations, exactly:

| Method and path | Success | Errors |
|---|---|---|
| `GET /health` | 200 | |
| `GET /health/ready` | 200 | 503 |
| `POST /auth/register` | 201 `UserRead` | 409, 422 |
| `POST /auth/login` (form: `username`, `password`) | 200 `TokenPair` | 401, 429 |
| `POST /auth/refresh` (`{refresh_token}`) | 200 `TokenPair` | 401 |
| `POST /auth/logout` (`{refresh_token}`) | 204 | 401 |
| `GET /users/me` | 200 `UserRead` | 401 |
| `GET /tasks` | 200 `TaskPage` | 401, 422, 429 |
| `POST /tasks` | 201 `TaskRead` + `Location` | 401, 422 |
| `GET /tasks/{task_id}` | 200 `TaskRead` | 401, 404 |
| `PUT /tasks/{task_id}` | 200 `TaskRead` | 401, 404, 422 |
| `PATCH /tasks/{task_id}` | 200 `TaskRead` | 401, 404, 422 |
| `DELETE /tasks/{task_id}` | 204 | 401, 404 |
| `POST /tasks/exports` | 202 `ExportRead` + `Location` | 401 |
| `GET /tasks/exports/{export_id}` | 200 `ExportRead` | 401, 404 |
| `GET /tasks/exports/{export_id}/download` | 200 `text/csv` | 401, 404, 409 |
| `GET /admin/users` | 200 `UserRead[]` | 401, 403 |

Schemas, exactly:
- `TaskRead`: `id` int, `title` str 1–200, `description` str ≤ 2000 or null, `status` enum `todo|in_progress|done` (default `todo`), `priority` enum `low|medium|high` (default `medium`), `due_date` date or null, `completed_at` datetime or null, `owner_id` int, `created_at`, `updated_at` datetime.
- `TaskCreate`: `title` (required), `description`, `status`, `priority`, `due_date`. `TaskUpdate` (PATCH): all optional. `TaskReplace` (PUT): same as `TaskCreate`.
- `TaskPage`: `items` `TaskRead[]`, `total` int, `limit` int, `offset` int. Query: `limit` 1–100 default 20; `offset` ≥ 0 default 0; `status`; `priority`; `due_before`, `due_after` (dates); `sort` one of `created_at`, `due_date`, `priority`, `title`, optionally prefixed `-`; default `-created_at`.
- `UserRead`: `id`, `email`, `full_name`, `role` enum `user|admin`, `created_at`. `UserCreate`: `email`, `full_name` 1–100, `password` 8–128.
- `TokenPair`: `access_token`, `refresh_token`, `token_type` = `bearer`, `expires_in` int seconds.
- `ExportRead`: `id`, `status` enum `pending|running|done|failed`, `created_at`, `download_url` str or null.
- `Problem`: `type`, `title`, `status`, `detail`, `instance`, optional `errors` array of `{field, message}`.
- Security scheme: OAuth2 password flow, token URL `/api/v1/auth/login`.
- Other user's task returns 404, not 403 (do not reveal existence). Record the reasoning in `design-notes.md`.

Checks:
```python
def test_contract_is_valid_openapi_3_1()                 # openapi-spec-validator
def test_contract_declares_exactly_the_agreed_operations()   # set of (method, path) equals the table above
def test_every_error_response_uses_problem_json()
def test_task_schema_enums_match()                       # status and priority enum values as above
```
Run-sheet: **Opening:** "The most expensive API bugs are decided before anyone writes code." **Break it:** first draft with `/getTasks` and `/deleteTask?id=`, then refactor to resources on camera; debate 403 versus 404 for someone else's task.

---

### Task 5: Lab 4, FastAPI application architecture

**Files:** Create `labs/lab-04-app-architecture/` with `app/main.py`, `app/config.py`, `app/api/v1/{router.py,health.py,tasks.py}`, `pyproject.toml` (ruff configured), `.env.example`, `lab.toml` (`mode="uvicorn"`, `services=[]`, `health="/api/v1/health"`); `checks/test_lab_04.py`; `instructor/lesson-04.md`

**Interfaces:**
- Produces `create_app() -> FastAPI`, `Settings` with `app_name: str = "Task Management API"`, `environment: str = "local"`, `api_port: int = 8000`; `get_settings() -> Settings` (cached).
- `GET /api/v1/health` → `{"status": "ok", "app": <app_name>, "environment": <environment>}`.
- `GET /api/v1/tasks` → list from an in-memory `dict[int, dict]` in `app/api/v1/tasks.py`, pre-filled with two dummy tasks.

Checks: `test_health_reports_app_name_from_settings`, `test_tasks_list_returns_two_dummy_tasks`, `test_docs_page_is_served` (`/docs` 200), `test_openapi_has_v1_prefix`, `test_env_var_overrides_setting` (via `run_in_lab` with `APP_NAME=X`, import settings, print).

Run-sheet: **Opening:** "One file works for a demo. Here is the layout that still works at fifty endpoints." **Break it:** register the router without the prefix and show the 404; put a typo in `.env` and show settings validation failing at start-up, which is what you want.

---

### Task 6: Lab 5, request handling and async

**Files:** Modify `app/api/v1/tasks.py`; create `app/api/v1/deps.py`; `checks/test_lab_05.py`; `instructor/lesson-05.md`

**Interfaces:** In-memory CRUD: `GET /tasks` (query `status`), `POST /tasks` 201 + `Location`, `GET/PUT/DELETE /tasks/{task_id}`. Bodies are plain `dict` for now (Pydantic comes next lesson). `deps.py` produces `get_task_store() -> dict[int, dict]` injected with `Depends`. A demo route `GET /api/v1/demo/slow?mode=sync|async|blocking` sleeps 1 s three ways.

Checks: `test_create_returns_201_and_location`, `test_get_unknown_task_returns_404`, `test_delete_returns_204`, `test_status_query_filters`, `test_path_param_must_be_int` (422), `test_async_sleep_does_not_block_other_requests` (5 concurrent `mode=async` calls finish in under 2.5 s), `test_blocking_sleep_in_async_route_serialises` (5 concurrent `mode=blocking` take over 4 s).

Run-sheet: **Opening:** "`async` does not make code fast. It makes waiting cheap. Let's prove it with a stopwatch." **Break it:** `time.sleep` inside `async def` and watch five requests queue; post a task with `title: 12345` and see it accepted, which sets up lesson 6.

---

### Task 7: Lab 6, Pydantic validation and serialisation

**Files:** Create `app/schemas/task.py`; modify `app/api/v1/tasks.py`; `checks/test_lab_06.py`; `instructor/lesson-06.md`

**Interfaces:** Produces `TaskStatus`, `TaskPriority` (`StrEnum`), `TaskCreate`, `TaskReplace`, `TaskUpdate`, `TaskRead` exactly as in the lab 3 contract (`owner_id` and `completed_at` absent until lab 9). Adds `PATCH /tasks/{task_id}` using `model_dump(exclude_unset=True)`. Validators: title is stripped and must not be blank; `due_date` may not be in the past on create. Unknown body fields are rejected (`extra="forbid"`).

Checks: `test_blank_title_rejected_422`, `test_title_over_200_rejected`, `test_unknown_status_rejected`, `test_past_due_date_rejected_on_create`, `test_extra_field_rejected`, `test_patch_changes_only_sent_fields`, `test_patch_can_set_description_to_null`, `test_response_matches_taskread_fields` (key set equality), `test_title_is_stripped`.

Run-sheet: **Opening:** "Never trust the client. Pydantic is the bouncer at the door." **Break it:** use one schema for create and read and leak an internal field; use `exclude_none` instead of `exclude_unset` and show you can no longer clear a description.

---

### Task 8: Lab 7, PostgreSQL and SQLAlchemy

**Files:** Create `compose.yaml` (service `db`, `postgres` pinned major, healthcheck, port `${DB_PORT:-5432}`, named volume), `app/db/{base.py,session.py}`, `app/models/task.py`; modify `app/config.py`, `app/main.py`, `app/api/v1/tasks.py`, `.env.example`, `lab.toml` (`services=["db"]`); `checks/test_lab_07.py`; `instructor/lesson-07.md`

**Interfaces:**
- `Settings` gains `database_url: str` (default `postgresql+asyncpg://taskapi:taskapi@localhost:5432/taskapi`), built from `DB_PORT` when set.
- `app/db/session.py` produces `engine`, `SessionFactory`, `async def get_session() -> AsyncIterator[AsyncSession]`.
- `Task` model: table `tasks`, columns per `TaskRead` minus `owner_id` and `completed_at`.
- Tables created with `Base.metadata.create_all` in the app lifespan (replaced in lab 9).
- This lab moves only `GET /tasks`, `POST /tasks`, `GET /tasks/{id}` to the database; the rest return 501 until lab 8.

Checks: `test_created_task_is_a_row_in_postgres` (create through the API, then query `tasks` directly with `asyncpg` on the harness's `DB_PORT`), `test_get_by_id_reads_from_db`, `test_timestamps_set_by_database`, `test_put_returns_501_for_now`, `test_health_still_ok`.

Run-sheet: **Opening:** "Restart the server from lesson 6 and your tasks are gone. Time for a real database." **Break it:** start the app before the database is healthy and read the connection error; forget `await session.commit()` and watch the row never appear.

---

### Task 9: Lab 8, CRUD and transactions

**Files:** Create `app/repositories/tasks.py`; modify `app/api/v1/tasks.py`; `checks/test_lab_08.py`; `instructor/lesson-08.md`

**Interfaces:** Produces `class TaskRepository` taking `AsyncSession`, with `async list(status: TaskStatus | None) -> list[Task]`, `get(task_id: int) -> Task | None`, `create(data: TaskCreate) -> Task`, `replace(task: Task, data: TaskReplace) -> Task`, `update(task: Task, data: TaskUpdate) -> Task`, `delete(task: Task) -> None`. The repository never commits; `get_session` commits on success and rolls back on exception (unit of work per request). Adds `POST /api/v1/tasks/bulk` accepting a list of `TaskCreate`, all-or-nothing. For the demonstration it accepts `?fail_after=N`, honoured only when `ENVIRONMENT=local`, which raises after N rows have been added to the session.

Checks: `test_crud_round_trip`; `test_put_replaces_omitted_fields_with_defaults`; `test_patch_keeps_omitted_fields`; `test_bulk_create_is_atomic` (post 3 tasks with `fail_after=2`; the response is an error and the table has zero new rows); `test_bulk_create_commits_all_on_success`; `test_updated_at_changes_on_update`; `test_delete_then_get_404`.

Run-sheet: **Opening:** "Two writes, one fails. What does your database look like now?" **Break it:** commit inside the repository per row and show the half-written bulk insert, then move the commit to the request boundary.

---

### Task 10: Lab 9, relational modelling and migrations

**Files:** Create `alembic.ini`, `migrations/` (async template), `migrations/versions/0001_initial.py`, `0002_task_completed_at.py`, `app/models/user.py`, `app/schemas/user.py`, `app/repositories/users.py`, `app/api/v1/users.py`, `app/seed.py`; modify `app/models/task.py`, schemas, `app/main.py` (remove `create_all`), `lab.toml` (`migrate=true`); `checks/test_lab_09.py`; `instructor/lesson-09.md`

**Interfaces:**
- `User` model: `id`, `email` (unique, lower-cased), `full_name`, `created_at`. `Task.owner_id` FK → `users.id`, `ON DELETE CASCADE`, not null. `Task.completed_at` set when status becomes `done`, cleared when it leaves `done`.
- Temporary until lab 11/12: `POST /api/v1/users` (`email`, `full_name`) → 201; `GET /api/v1/users/{user_id}/tasks`; `TaskCreate` takes `owner_id` in the body. The lab README states this is deliberate and insecure, and that lesson 12 removes it.
- `python -m app.seed` creates users `alice@example.com`, `bob@example.com`, `admin@example.com` and 12 tasks (5, 5, 2), idempotently.

Checks: `test_migrations_are_rerunnable` (`alembic upgrade head` twice exits 0), `test_downgrade_to_base_and_back` , `test_task_requires_existing_owner` (unknown `owner_id` → 422, not 500), `test_duplicate_email_rejected_409`, `test_email_is_case_insensitive`, `test_deleting_user_cascades_tasks` (direct SQL), `test_completed_at_set_and_cleared`, `test_seed_is_idempotent` (run twice, 3 users and 12 tasks), `test_no_create_all_in_app` (source grep).

Likely needs `starter/` (Alembic `env.py` boilerplate, seed script).

Run-sheet: **Opening:** "`create_all` got us started. It cannot change a table that already holds data." **Break it:** add a `NOT NULL` column in a migration against a table with rows and read the failure; hand-edit the database and show autogenerate noticing the drift.

---

### Task 11: Lab 10, error handling

**Files:** Create `app/core/errors.py`; modify `app/main.py`, routers; add `problem` usage to `checks/helpers.py`; `checks/test_lab_10.py`; `instructor/lesson-10.md`

**Interfaces:** Produces `class AppError(Exception)` with `status: int`, `title: str`, `type_slug: str`, `detail: str`; subclasses `NotFoundError` (404), `ConflictError` (409), `UnauthorizedError` (401), `ForbiddenError` (403), `RateLimitedError` (429, carries `retry_after: int`). `register_error_handlers(app: FastAPI) -> None` handles `AppError`, `RequestValidationError` (422 with `errors: [{field, message}]`, `field` as dotted path without the `body.` prefix), `StarletteHTTPException`, and bare `Exception` (500, generic detail, real error logged). `type` is `https://taskapi.example/problems/<type_slug>`; `instance` is the request path.

Checks: `test_404_is_problem_json`, `test_validation_error_lists_fields`, `test_unknown_route_is_problem_json`, `test_405_is_problem_json`, `test_500_hides_internals` (local-only route `GET /api/v1/demo/boom` raises `RuntimeError("secret detail")`; body must not contain it), `test_duplicate_email_is_409_problem`, `test_integrity_error_never_returns_500`.

Run-sheet: **Opening:** "Your API's errors are part of its interface. Right now ours has four different shapes." **Break it:** show the four shapes side by side before fixing; leak a stack trace in a 500 and discuss what an attacker learns.

---

### Task 12: Lab 11, authentication with OAuth 2.0 and JWT

**Files:** Create `app/core/security.py`, `app/models/refresh_token.py`, `app/repositories/refresh_tokens.py`, `app/services/auth.py`, `app/schemas/auth.py`, `app/api/v1/auth.py`, `migrations/versions/0003_auth.py`; modify `users.py` (remove `POST /users`, add `GET /users/me`), `deps.py`, `seed.py` (all seed passwords `Password123!`), `.env.example`, `checks/helpers.py`; `checks/test_lab_11.py`; `instructor/lesson-11.md`

**Interfaces:**
- `Settings` gains `secret_key: str` (no default; `.env.example` value `change-me-this-is-a-fake-dev-key-0000`), `access_token_minutes: int = 15`, `refresh_token_days: int = 7`.
- `security.py`: `hash_password(plain: str) -> str`, `verify_password(plain: str, hashed: str) -> bool`, `create_access_token(user_id: int, role: str) -> str` (HS256; claims `sub`, `role`, `exp`, `iat`, `jti`), `decode_access_token(token: str) -> dict` (raises `UnauthorizedError`), `new_refresh_token() -> tuple[str, str]` (opaque value, SHA-256 hash).
- `refresh_tokens` table: `id`, `user_id`, `token_hash` (unique), `expires_at`, `revoked_at`, `replaced_by_id`, `created_at`.
- Rotation rule: a refresh token works once. Using it revokes it and issues a new pair. Presenting an already-revoked token revokes every live refresh token of that user and returns 401.
- `deps.py`: `async def get_current_user(...) -> User`, alias `CurrentUser = Annotated[User, Depends(get_current_user)]`.
- All `/tasks` routes now require a valid access token but are not yet scoped by owner (lesson 12).
- `checks/helpers.py` gains `register(api, email, password="Password123!", full_name="Test User") -> dict` and `auth_headers(api, email, password="Password123!") -> dict[str, str]`.
- Login failure message is identical for unknown e-mail and wrong password.

Checks: `test_register_returns_201_without_password_fields`, `test_duplicate_register_409`, `test_weak_password_422`, `test_login_returns_token_pair_with_expires_in_900`, `test_login_wrong_password_and_unknown_user_look_identical`, `test_me_requires_token_401`, `test_garbage_token_401_problem`, `test_token_signed_with_other_key_401`, `test_expired_access_token_401` (forge with the fake key and past `exp`), `test_alg_none_token_rejected`, `test_refresh_rotates_and_old_token_stops_working`, `test_reusing_rotated_refresh_token_revokes_family`, `test_logout_revokes_refresh_token`, `test_password_stored_as_argon2_hash` (direct SQL, value starts with `$argon2`), `test_401_has_www_authenticate_bearer`.

Needs `starter/` (schemas, model, migration, repository); live typing covers hashing, token creation, login, the dependency, and refresh rotation.

Run-sheet: **Opening:** "A JWT is not encrypted. Let me paste ours into a decoder and read it to you." **Break it:** decode the token on camera; set a 5-second expiry and watch it die; replay a used refresh token and watch the whole session get revoked.

---

### Task 13: Lab 12, authorisation and access control

**Files:** Create `app/api/v1/admin.py`, `migrations/versions/0004_user_role.py`, `labs/lab-12-authorization/owasp-api-top10.md`; modify task repository and router, schemas (drop `owner_id` from `TaskCreate`), `deps.py`, `seed.py` (admin role); `checks/test_lab_12.py`; `instructor/lesson-12.md`

**Interfaces:** `TaskRepository.__init__(session, owner_id: int)`; every query filters by owner. `deps.py` adds `require_admin` → raises `ForbiddenError`. `GET /api/v1/admin/users` (admin only). Removes `GET /users/{user_id}/tasks`. `role` is never accepted from a request body. `owasp-api-top10.md`: one row per OWASP API Security Top 10 (2023) item, with columns `Risk`, `Where it could hit this API`, `What we built`, `Which lab`; items not yet addressed say so and name the later lab.

Checks: `test_user_sees_only_own_tasks_in_list`, `test_other_users_task_get_put_patch_delete_all_404`, `test_owner_id_in_body_is_rejected_422`, `test_register_with_role_admin_is_rejected_422`, `test_created_task_belongs_to_caller`, `test_admin_route_403_for_user`, `test_admin_route_200_for_admin`, `test_admin_route_401_without_token`, `test_owasp_table_has_ten_rows`.

Run-sheet: **Opening:** "Last lesson we checked who you are. We never checked what you're allowed to touch. Let me log in as Bob and read Alice's tasks." **Break it:** do exactly that against lab 11's state (BOLA, the number one API risk); send `"role": "admin"` at registration and show why `extra="forbid"` mattered.

---

### Task 14: Lab 13, pagination, filtering, sorting, rate limiting

**Files:** Create `app/schemas/common.py`, `app/core/rate_limit.py`, `migrations/versions/0005_task_indexes.py`; modify task repository, router, auth router, `config.py`; `checks/test_lab_13.py`; `instructor/lesson-13.md`

**Interfaces:**
- `common.py`: `class Page[T](BaseModel)` with `items`, `total`, `limit`, `offset`; `class TaskQuery(BaseModel)` holding the query parameters from the lab 3 contract, used as `Annotated[TaskQuery, Query()]`.
- `TaskRepository.list(query: TaskQuery) -> tuple[list[Task], int]`. Sort column resolved through a fixed `dict[str, Column]`; `priority` sorts low < medium < high, not alphabetically. Ties broken by `id`.
- `rate_limit.py`: `class RateLimitStore(Protocol)` with `async def hit(key: str, window_seconds: int) -> int`; `class InMemoryStore`; `def rate_limit(name: str, limit: int, window_seconds: int, key: Literal["ip", "user"]) -> dependency`. Fixed-window counter. On breach raises `RateLimitedError` with `Retry-After`. Responses carry `X-RateLimit-Limit` and `X-RateLimit-Remaining`.
- Limits from settings: `rate_limit_login: int = 5` per 60 s per IP; `rate_limit_api: int = 100` per 60 s per user. Indexes: `(owner_id, status)`, `(owner_id, due_date)`.

Checks: `test_default_page_is_20_newest_first`, `test_limit_and_offset_walk_all_items_without_duplicates`, `test_total_ignores_limit`, `test_limit_0_101_and_negative_offset_are_422`, `test_filter_by_status_and_priority_combined`, `test_due_before_and_after`, `test_sort_by_priority_is_semantic`, `test_descending_sort_prefix`, `test_unknown_sort_field_422_not_500`, `test_sql_injection_in_sort_is_422`, `test_sixth_login_in_a_minute_is_429_with_retry_after`, `test_rate_limit_headers_present`, `test_api_limit_is_per_user` (run with `RATE_LIMIT_API=3`).

Probably needs `starter/` (schemas, migration).

Run-sheet: **Opening:** "Alice has two hundred thousand tasks. `GET /tasks` just took down the server." **Break it:** seed 50 000 tasks and time the unpaginated list; pass the sort field straight into `order_by(text(...))` and inject through it, then whitelist; explain when offset paging falls over and what cursor paging does about it.

---

### Task 15: Lab 14, background processing

**Files:** Create `app/services/email.py`, `app/services/exports.py`, `app/models/task_export.py`, `app/repositories/exports.py`, `app/api/v1/exports.py`, `migrations/versions/0006_task_exports.py`; modify auth router, `config.py`; `checks/test_lab_14.py`; `instructor/lesson-14.md`

**Interfaces:**
- `email.py`: `class EmailSender(Protocol)` with `async def send(to: str, subject: str, body: str) -> None`; `class OutboxEmailSender` writing one JSON file per message into `settings.outbox_dir` (default `outbox`). `get_email_sender()` dependency.
- Registration schedules a welcome e-mail with `BackgroundTasks`; a sender failure never affects the 201.
- `POST /tasks/exports` → 202, body `ExportRead` with `status="pending"`, `Location` header to the status URL. The background function opens its own session (the request's session is closed by then), writes CSV to `settings.exports_dir`, sets `done` or `failed`. `download` returns 409 until `done`. Exports are owner-scoped. Route order: `/tasks/exports` is registered before `/tasks/{task_id}`.
- `Settings.export_delay_seconds: float = 0` (set to 3 on camera to show polling).

Checks: `test_register_returns_before_email_and_outbox_gets_one_file`, `test_register_succeeds_when_email_sender_fails` (run with `OUTBOX_DIR` pointing at an unwritable path), `test_export_returns_202_with_location`, `test_export_becomes_done_and_csv_has_header_plus_one_row_per_task`, `test_download_before_done_is_409` (with `EXPORT_DELAY_SECONDS=2`), `test_other_users_export_is_404`, `test_csv_contains_only_callers_tasks`, `test_exports_path_is_not_parsed_as_task_id`.

Run-sheet: **Opening:** "Should a user wait for an e-mail server before they see 'account created'?" **Break it:** reuse the request's session inside the background task and read the closed-session error; kill the server mid-export and show the job stuck at `running`, which is the honest limit of in-process tasks and the reason queues exist.

---

### Task 16: Lab 15, automated testing with Pytest

**Files:** Create `tests/conftest.py`, `tests/factories.py`, `tests/test_health.py`, `test_auth.py`, `test_tasks_crud.py`, `test_tasks_query.py`, `test_authorization.py`, `test_exports.py`, `test_errors.py`, `tests/unit/test_security.py`, `tests/unit/test_rate_limit.py`; modify `pyproject.toml` (pytest and coverage config, `--cov=app --cov-fail-under=85`), `compose.yaml` (init script creating database `taskapi_test`); `checks/test_lab_15.py`; `instructor/lesson-15.md`

**Interfaces:** `tests/conftest.py` produces fixtures `engine` (session scope; runs migrations on `taskapi_test`), `session` (function scope; outer transaction plus savepoint, rolled back after each test), `client` (`httpx.AsyncClient` over `ASGITransport` with `get_session` overridden to the test session and the rate limiter store reset), `user` and `other_user` (`User`), `auth_client` (client with a bearer header for `user`), `admin_client`. `factories.py`: `make_user(session, **overrides) -> User`, `make_task(session, owner: User, **overrides) -> Task`. Tests never share state and pass in any order; `pytest-randomly` is a dev dependency so every run shuffles them.

Checks: `test_lab_suite_passes` (`run_in_lab(15, ["uv", "run", "pytest", "-q"])` with `db` up; exit 0), `test_coverage_threshold_is_configured_at_85`, `test_suite_leaves_test_database_empty` (row counts zero after the run), `test_suite_passes_in_random_order` (two different seeds).

Needs `starter/`: most test files are pre-written. Live typing: `conftest.py` rollback fixture, one CRUD test, one authorisation test, one parametrised validation test, one unit test, then run coverage.

Run-sheet: **Opening:** "We've been testing by clicking around for fourteen lessons. One command replaces all of it." **Break it:** remove the rollback and watch the second test fail on leftover data; delete the owner filter in the repository and watch the authorisation test catch the lesson 12 bug.

---

### Task 17: Lab 16, documentation and OpenAPI

**Files:** Create `scripts/export_openapi.py`, `scripts/contract_check.py`, `openapi.json` (generated, committed), `postman/task-api.postman_collection.json`, `postman/local.postman_environment.json`; modify `app/main.py` (title, version `1.0.0`, description, tag metadata, contact), every router (`summary`, `responses` with `Problem` model, examples on schemas), `app/core/errors.py` (exports `PROBLEM_RESPONSES: dict[int, dict]`); copy `labs/lab-03-contract-design/openapi.yaml` to `contract/openapi.yaml`; `checks/test_lab_16.py`; `instructor/lesson-16.md`

**Interfaces:** `python -m scripts.export_openapi` writes `openapi.json`. `python -m scripts.contract_check contract/openapi.yaml openapi.json` exits 0 when the two agree on the set of (method, path), the success status of each, the declared error statuses, and the property names of each named schema; otherwise prints a diff and exits 1. Demo and bulk routes carry `include_in_schema=False`.

Checks: `test_every_operation_has_summary_and_tag`, `test_every_error_status_documents_problem_json`, `test_security_scheme_is_oauth2_password`, `test_committed_openapi_json_is_up_to_date`, `test_contract_check_passes`, `test_contract_check_fails_when_a_path_is_removed` (mutate a copy), `test_postman_collection_covers_every_operation`, `test_schemas_have_examples`.

Run-sheet: **Opening:** "In lesson 3 we wrote a contract. Did we keep our promise? Let's diff it." **Break it:** run the contract check before fixing two real drifts found during the build (keep whichever two it finds as the on-camera example; if it finds none, rename one response field in a scratch copy).

---

### Task 18: Lab 17, external API integration and API management

**Files:** Create `notification_service/{main.py,Dockerfile}`, `app/services/notifications.py`, `docs/api-versioning.md`; modify `compose.yaml` (service `notify`, port `${NOTIFY_PORT:-8100}`), `config.py`, task router (notify when a task becomes `done`), `app/main.py` (CORS), `lab.toml` (`services=["db","notify"]`), tests; `checks/test_lab_17.py`; `instructor/lesson-17.md`

**Interfaces:**
- `notification_service`: `POST /notifications` (`{user_email, message}`) → 202; `GET /notifications` lists what it received; `POST /_control` (`{fail_next: int, delay_ms: int}`) makes it return 503 for the next N calls or respond slowly.
- `notifications.py`: `class NotificationClient` built on one shared `httpx.AsyncClient` created in the app lifespan; `async def task_completed(user_email: str, task_title: str) -> bool`. Timeout 2 s total; up to 3 attempts; backoff 0.2 s then 0.4 s; retries only on timeouts, connection errors and 5xx; returns `False` after the last failure and logs it. Called through `BackgroundTasks`, so a dead service never slows or fails the PATCH.
- `Settings`: `notify_base_url: str = "http://localhost:8100"`, `cors_origins: list[str] = []`.
- `docs/api-versioning.md`: URL versioning policy, what counts as a breaking change, `Deprecation` and `Sunset` headers, and a short paragraph on what an API gateway adds.
- Lab tests mock the service with `respx`.

Checks: `test_completing_a_task_sends_one_notification`, `test_not_sent_when_status_unchanged`, `test_two_failures_then_success_delivers_once` (`fail_next=2`), `test_patch_still_200_fast_when_service_is_down` (stop `notify`; response under 1 s), `test_slow_service_times_out_and_gives_up` (`delay_ms=3000`), `test_4xx_is_not_retried`, `test_cors_preflight_allowed_for_configured_origin_only`, `test_lab_suite_passes`.

Run-sheet: **Opening:** "The moment you call someone else's API, their outage is your outage, unless you design for it." **Break it:** call with no timeout against the slowed service and watch the request hang; retry a 400 forever; then add the timeout, the bounded retry and the fallback.

---

### Task 19: Lab 18, Docker, CI/CD and cloud deployment

**Files:** Create `Dockerfile` (multi-stage, uv, non-root user, `HEALTHCHECK`), `.dockerignore`, `scripts/start.sh` (migrate then start uvicorn), `.github/workflows/ci.yml` (inside the lab folder: lint with ruff, test with a Postgres service container, build image, push to `ghcr.io/${{ github.repository }}` on `main`), `render.yaml`, `deploy/README.md`; modify `compose.yaml` (service `api`, built from the Dockerfile, depends on healthy `db`), `lab.toml` (`mode="compose"`); modify root `.github/workflows/checks.yml` only if compose mode needs it; `checks/test_lab_18.py`; `instructor/lesson-18.md`

**Interfaces:** `docker compose up -d --build --wait` brings up the whole stack with migrations applied; `docker compose exec api python -m app.seed` seeds. `deploy/README.md`: step-by-step Render deployment from the published image (web service, managed Postgres, env vars, health check path), plus a two-line note each on Fly.io and AWS as alternatives. Nothing is deployed by this task.

Checks: `test_stack_starts_and_health_is_ok` (compose mode), `test_migrations_applied_on_start`, `test_container_runs_as_non_root` (`docker compose exec api id -u` ≠ 0), `test_image_has_no_env_file_or_tests` (`.env`, `tests/` absent in image), `test_lab_ci_workflow_is_valid` (parses; has jobs `lint`, `test`, `build`), `test_start_script_has_lf_endings`, `test_render_blueprint_parses`.

Run-sheet "Lab walkthrough" includes the demo-repository step from the spec: copy this lab folder to a new directory, `git init`, `gh repo create <demo> --private --source . --push`, and show the pipeline running and the image appearing in the registry. "Before recording" lists deleting the previous demo repository.

Needs `starter/` (`.dockerignore`, `render.yaml`, workflow skeleton).

Run-sheet: **Opening:** "'Works on my machine' is not a deployment strategy." **Break it:** build the naive single-stage image and compare its size to the multi-stage one; push a commit with a failing test and watch the pipeline refuse to build.

---

### Task 20: Lab 19, performance, caching and observability

**Files:** Create `app/core/cache.py`, `app/core/logging.py`, `app/core/middleware.py`, `loadtest/` (tool is the builder's choice; must run from Docker so nothing is installed locally); modify `compose.yaml` (service `redis`), `config.py`, `rate_limit.py` (add `RedisStore`), task router and repository call sites, `health.py`, `main.py`, tests; `checks/test_lab_19.py`; `instructor/lesson-19.md`

**Interfaces:**
- `Settings`: `redis_url: str = "redis://localhost:6379/0"`, `cache_ttl_seconds: int = 60`, `log_format: Literal["json", "console"] = "json"`.
- `cache.py`: `class TaskCache` with `async get(key: str) -> str | None`, `async set(key: str, value: str) -> None`, `async invalidate_user(user_id: int) -> None`. Keys are `tasks:{user_id}:v{n}:{hash of path and query}` where `n` is a per-user version counter in Redis; invalidation increments it. `GET /tasks` and `GET /tasks/{id}` are cached; every write by that user invalidates. If Redis is down the API still answers from the database (cache errors are logged, never raised). Responses carry `X-Cache: hit|miss`.
- `RedisStore` implements `RateLimitStore` with `INCR` + `EXPIRE`.
- `middleware.py`: request-id middleware (accepts incoming `X-Request-ID` or generates one, echoes it in the response, binds it into every log line through a `ContextVar`); access-log middleware (method, path, status, duration ms, user id when known).
- `logging.py`: `configure_logging(fmt: str) -> None`, standard library only, one JSON object per line.
- `GET /metrics` in Prometheus text format (request count and latency histogram by method, route template and status). `GET /api/v1/health/ready` checks database and Redis, returns 503 with which one failed.

Checks: `test_second_get_is_a_cache_hit`, `test_write_invalidates_list_and_item`, `test_cache_is_per_user` (Bob never receives Alice's cached list), `test_api_works_with_redis_stopped`, `test_ready_is_503_when_redis_stopped_and_names_it`, `test_rate_limit_survives_api_restart` (`docker compose restart api` mid-window), `test_request_id_echoed_and_generated`, `test_logs_are_json_with_request_id` (`docker compose logs api`), `test_logs_never_contain_passwords_or_tokens` (after a login), `test_metrics_exposes_request_histogram_by_route_template` (label is `/api/v1/tasks/{task_id}`, not `/api/v1/tasks/7`), `test_lab_suite_passes`.

Needs `starter/` (logging formatter, middleware skeleton, load-test files).

Run-sheet: **Opening:** "It's 3 a.m. and the API is slow. What do you look at first? Right now: nothing. Let's fix that before we make it faster." **Break it:** cache without the user in the key and serve Alice's tasks to Bob; forget invalidation and show a stale list; run the load test before and after caching and read the numbers aloud.

---

### Task 21: Lab 20, complete and validate

**Files:** Create `e2e/task-api-e2e.postman_collection.json` (register → login → create → list with filters → update → complete → export → poll → download → refresh → logout → negative cases, each request with Postman test scripts), `e2e/docker.postman_environment.json`, `scripts/validate.py`, `SECURITY-CHECKLIST.md`; modify `compose.yaml` (service `e2e` using the `postman/newman` image under profile `e2e`), lab `README.md` (final, complete); `checks/test_lab_20.py`; `instructor/lesson-20.md`

**Interfaces:** `python scripts/validate.py` runs, in order, and prints one PASS or FAIL line each: stack up and healthy; seed; lab test suite inside the container image's source (`uv run pytest`); `contract_check`; `docker compose --profile e2e run --rm e2e`; ruff; then tears down. Exit code 0 only if all pass. `SECURITY-CHECKLIST.md`: the lab 12 OWASP table brought up to date, every row now pointing at code and a test.

Checks: `test_validate_script_exits_zero`, `test_e2e_collection_has_at_least_25_assertions`, `test_security_checklist_has_no_open_rows`, `test_final_readme_has_one_command_start`, `test_seeded_login_works` (`alice@example.com` / `Password123!`).

Run-sheet: **Opening:** "Twenty lessons ago this was an empty folder. Today we prove it's finished, without clicking a single button." **Break it:** introduce one regression (remove the owner filter), run `validate.py`, and count how many independent safety nets catch it.

---

### Task 22: Client-facing front page, walkthrough, final verification

**Files:** Modify `README.md`, `docs/decisions.md`; create `docs/client-walkthrough.md`; modify `checks/test_front_page.py`

- [ ] **Step 1: Extend the failing test.**

```python
def test_course_map_has_20_rows_each_linking_lab_and_runsheet()
def test_front_page_shows_one_command_start_for_lab_20()     # contains "docker compose up" and the lab 20 path
def test_front_page_mentions_seed_login_and_docs_url()        # alice@example.com, /docs
def test_decisions_doc_lists_all_15_choices_with_pick()
def test_walkthrough_exists_and_links_resolve()
```
- [ ] **Step 2:** Run `uv run --project checks pytest checks/test_front_page.py -v`; expect failures.
- [ ] **Step 3:** Finish `README.md` per spec section 5.5. Add a "Starter files" line explaining why some labs have a `starter/` folder (25–35 minute videos).
- [ ] **Step 4:** Update `docs/decisions.md`: for each of the 15 choices, the variants, the pick, and one line on what actually happened during the build (including any pick that had to change, with the reason).
- [ ] **Step 5:** Write `docs/client-walkthrough.md`, about ten minutes: (1) front page and course map, 1 min; (2) start lab 20 with one command, open `/docs`, log in as Alice, create and complete a task, 3 min; (3) open `lesson-11.md` to show how a lesson runs on camera, including the break-it moments, 2 min; (4) show lab 11 versus lab 12 folders to show the per-lesson progression, 1 min; (5) green Checks run with 20 lab jobs, 1 min; (6) `docs/decisions.md` and the note that the split adapts to their content, 2 min.
- [ ] **Step 6:** Run the full suite locally: `uv run --project checks pytest checks -v`. Expected: all pass.
- [ ] **Step 7:** Scan history for secrets: `git log -p | grep -inE "secret|password|token" ` and confirm every hit is a fake value from `.env.example`, a test, or documentation.
- [ ] **Step 8:** Rehearse on this Windows machine: for labs 4, 7, 11, 18 and 20, follow the lab README from a fresh clone in PowerShell and confirm the start command works as written. Fix any command that does not.
- [ ] **Step 9:** Commit, push, `gh run watch`. Expected: `repo` job and all 20 lab jobs green.
- [ ] **Step 10:** Open a pull request from `build/course-labs` to `main` (`gh pr create`) and stop. Merging is the owner's call.
