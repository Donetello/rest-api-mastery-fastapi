# Lesson 04: FastAPI application architecture

## Outcome

The student can set up a FastAPI project with uv, build the app from a factory function, read configuration from the environment with `pydantic-settings`, and mount versioned routers under `/api/v1`, in a layout that still works at fifty endpoints.

## Before recording

- Start folder: an empty folder (suggested name `task-api`). The reference end state is `labs/lab-04-app-architecture`; keep it open in a second window. No starter files: the whole lab is typed.
- Typed by hand (about 78 non-blank lines, counted by `python tools/typed_lines.py 4`): the ruff block of `pyproject.toml`, `app/config.py`, `app/api/v1/health.py`, `app/api/v1/tasks.py`, `app/api/v1/router.py`, `app/main.py`. Created by commands: the rest of `pyproject.toml`, `uv.lock`, the empty `__init__.py` files. `.env.example` is three short lines.
- Reset: delete the folder you typed in and make a new empty one; nothing else is stored. Check that port 8000 is free.
- On screen: editor with the empty folder, one terminal, a browser tab for `http://127.0.0.1:8000/docs`. Show that `uv --version` works; installing uv is not part of this video.
- Rehearse the lab once on Windows (PowerShell), and run the finished lab's check: `uv run --project checks pytest checks/test_lab_04.py -v` from the repository root.

## Opening

- "One file works for a demo. Here is the layout that still works at fifty endpoints."
- Show a 600-line `main.py` with routes, config and data mixed (a mock-up slide is enough): where would endpoint 51 go?
- Today: the skeleton every later lab copies and grows. Almost no features, all structure.

## Concepts

- Project with uv: `pyproject.toml` lists dependencies, `uv.lock` pins the whole tree, `uv run` uses the project's own virtual environment. Java analogy: `pom.xml` plus a lock file. Pin exact versions so every student gets the same behaviour; `requirements.txt` is exported for pip users.
- ruff: one tool for lint and format; show the config, run it once.
- App factory: `create_app()` returns a configured `FastAPI` object; `app = create_app()` is the one line uvicorn needs. Why: the same function can build a differently configured app for tests (lesson 15).
- Layered layout: `app/main.py` (assembly), `app/config.py` (settings), `app/api/v1/` (HTTP only). Later labs add `schemas/`, `models/`, `repositories/`, `services/`. Rule: a file has one reason to change.
- `APIRouter`: a group of endpoints with its own prefix and tag; routers nest. Analogy: a controller class in Spring, but just an object.
- URL versioning: the prefix `/api/v1` is added in exactly one place, so a `/api/v2` is one line later. Matches the contract from lab 3.
- Settings from the environment: the twelve-factor idea, configuration lives outside the code. `BaseSettings` reads environment variables and `.env`, converts types (`API_PORT` becomes an `int`) and fails when a value is wrong.
- Order of precedence: environment variable beats `.env` beats the default in the class.
- `get_settings()` with `lru_cache`: build it once, reuse it. In lesson 15 we will swap it in tests.
- `.env` is never committed; `.env.example` is, with default or fake values.
- Free documentation: `/docs` (Swagger UI) and `/openapi.json` are generated from the code. Compare with the contract from lab 3; later labs make them match.
- In-memory dict as a stand-in "database": an honest placeholder until lab 7. The two dummy tasks already use the field names of `TaskRead`.

## Lab walkthrough

Start in the empty folder. Each step ends with something visible.

1. Create the project. Run `uv init --bare --python 3.13 --name task-api`, then `uv add fastapi "uvicorn[standard]" pydantic-settings` and `uv add --dev ruff`. Open `pyproject.toml`. Say: "dependencies in one file, exact versions in `uv.lock`." Change each `>=` to `==` so the versions are pinned, and type the `[tool.ruff]` block (line length 100, Python 3.13, rules `E F I B UP`). Run `uv run ruff check .`. Checkpoint: "All checks passed!" and a `.venv` folder appears.
2. Create the package. Make the folders `app/api/v1` and an empty `__init__.py` in `app`, `app/api` and `app/api/v1` (PowerShell: `New-Item app/__init__.py`; bash or zsh: `touch app/__init__.py`). Say: "`__init__.py` makes a folder a package, so `app.config` can be imported." Checkpoint: the tree in the editor matches the diagram on the slide.
3. The factory, running first. Type `app/main.py` with only the factory: `create_app()` builds `FastAPI(title="Task Management API")` and returns it; below it `app = create_app()`. Start the server and leave it running for the rest of the lab: `uv run uvicorn app.main:app --reload`. Open `http://127.0.0.1:8000/docs`. Checkpoint: Swagger UI with the title "Task Management API" and "No operations defined in spec". Say: "an empty app already has documentation; from here every save reloads the server."
4. Settings. Type `app/config.py`: the `Settings` class (`app_name`, `environment`, `api_port` with their defaults), `model_config` with `env_file=".env"`, and `get_settings()` with `@lru_cache`. In a second terminal run `uv run python -c "from app.config import get_settings; print(get_settings())"`. Checkpoint: the three default values print. Run it again with `APP_NAME=Hello` set (PowerShell: `$env:APP_NAME = "Hello"`; bash or zsh: `export APP_NAME=Hello`), then remove it (PowerShell: `Remove-Item Env:APP_NAME`; bash or zsh: `unset APP_NAME`). Checkpoint: `app_name` is now `Hello`. Then change `main.py`: import `get_settings`, call it inside `create_app()` and use `settings.app_name` as the title. Checkpoint: refresh `/docs`, same title, now coming from settings.
5. Health route, mounted under the prefix. Type `app/api/v1/health.py`: a router with the tag "Health" and `GET /health` returning status, app name and environment from `get_settings()`. Say: "no `/api/v1` here; the router does not know where it is mounted." Type `app/api/v1/router.py` with `api_router = APIRouter()` and one `include_router` call for health ("the one place to register a router"). In `main.py` import `api_router` and add `app.include_router(api_router, prefix="/api/v1")`. Checkpoint: open `/api/v1/health`: JSON with `"status": "ok"` and the app name. `/docs` now lists `GET /api/v1/health` under Health.
6. Tasks route. Type `app/api/v1/tasks.py`: a router with prefix `/tasks`, the `TASKS` dictionary with the first task (every field of `TaskRead` except `owner_id` and `completed_at`, which arrive in lab 9), copy it for the second, and `list_tasks` returning the values. Say: "a dictionary is our database until lab 7." Add the second `include_router` call in `router.py`. Checkpoint: open `/api/v1/tasks`: two tasks. `/docs` shows both paths grouped under Health and Tasks, all starting with `/api/v1`.
7. Environment file. Type `.env.example` with the three settings and their default values, then copy it to `.env` (PowerShell: `Copy-Item .env.example .env`; bash or zsh: `cp .env.example .env`). Say: "`.env` is yours and stays out of git; `.env.example` is the template." Checkpoint: show `.env` in the editor tree. Edit `APP_NAME` in `.env` and save. `--reload` does not watch `.env`, so stop with Ctrl+C and start again. Checkpoint: `/api/v1/health` shows the new name and the docs title changes. Put the value back.
8. Check it. From the repository root: `uv run --project checks pytest checks/test_lab_04.py -v`. Checkpoint: all tests pass. Say: "from now on every lab copies this folder and adds one layer."

## Break it on purpose

- Forget the prefix. In `main.py` change the line to `app.include_router(api_router)`. Save; `--reload` restarts. Open `/api/v1/health`: 404 `Not Found`. Open `/health`: it works, in the wrong place. Open `/docs` and look at the paths. Say: "the router did what we told it." Put `prefix="/api/v1"` back. Checkpoint: `/api/v1/health` answers again.
- Typo in `.env`. Set `API_PORT=eighty` and restart the server. It does not start: a `ValidationError` for `api_port`, "Input should be a valid integer". Say: "this is what you want: fail at start-up with the setting's name, not at 3 a.m. when the code first uses it." Fix the value. Mention: a misspelt name (`APP_NMAE`) is ignored by design (`extra="ignore"`), so the default applies silently; the check is on values, not names.

## Recap and next lesson

- Structure first: factory, settings, routers, one prefix in one place.
- Configuration comes from the environment; wrong values stop the app at start-up.
- `/docs` comes free, and the `/api/v1` paths already line up with the lab 3 contract.
- Next: lesson 5, request handling and async: path and query parameters, and what `async def` really changes.

## Timing

- Opening: 2 min
- Concepts: 9 min
- Lab walkthrough: 15 min
- Break it on purpose: 4 min
- Recap and next lesson: 2 min
