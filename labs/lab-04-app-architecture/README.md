# Lab 4: FastAPI application architecture

The first real application. It does very little (a health check and a list of two
dummy tasks) but it has the layout every later lab grows in: an app factory,
settings read from the environment, and routers that live under `/api/v1`.

## What it adds

| File | Purpose |
|---|---|
| `app/main.py` | `create_app()` builds the `FastAPI` object and mounts the v1 router under `/api/v1`; `app = create_app()` is what uvicorn starts |
| `app/config.py` | `Settings` (`app_name`, `environment`, `api_port`) read from environment variables and `.env`; `get_settings()` builds it once |
| `app/api/v1/router.py` | Collects the v1 routers into one |
| `app/api/v1/health.py` | `GET /api/v1/health` |
| `app/api/v1/tasks.py` | `GET /api/v1/tasks`, answered from two dummy tasks held in a dictionary |
| `pyproject.toml`, `uv.lock` | Dependencies pinned to exact versions, plus ruff configuration |
| `requirements.txt` | The same pins for anyone who prefers pip |
| `.env.example` | The settings with their default values; copy it to `.env` |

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

- <http://127.0.0.1:8000/api/v1/health> answers `{"status": "ok", "app": "Task Management API", "environment": "local"}`.
- <http://127.0.0.1:8000/api/v1/tasks> lists two tasks.
- <http://127.0.0.1:8000/docs> is the interactive documentation FastAPI generates; the paths in it all start with `/api/v1`.
- Change `APP_NAME` in `.env`, restart, and the health answer changes. An environment variable beats the `.env` file.

To run the check, from the repository root:

```
uv run --project checks pytest checks/test_lab_04.py -v
```

## Reset

Stop the server with Ctrl+C. Nothing is stored; delete `.env` to go back to the defaults.
