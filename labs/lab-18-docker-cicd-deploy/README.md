# Lab 18: Docker, CI/CD and cloud deployment

Until now the API ran on your machine with `uvicorn`, and only its dependencies (the database and the notification stand-in) ran in
containers. Here the API goes into a container too, a pipeline checks every push, and the files for a cloud deployment are ready.
**Nothing is deployed and nothing is published by this lab**: no cloud account, no registry, no GitHub repository is touched until
you do it yourself (the demo in the run-sheet, and `deploy/README.md`). The behaviour of the API is lab 17's; `openapi.json` and the
contract check are unchanged.

Docker Desktop (or Docker Engine with the Compose plugin) must be running.

## What it adds

| File | Purpose |
|---|---|
| `Dockerfile` | two stages. **build**: `uv sync --locked --no-dev` installs the locked dependencies into `/opt/venv`. **run**: the same pinned Python image, the venv, `app/`, `migrations/`, `alembic.ini` and `scripts/start.sh`, nothing else (no uv, no dev tools, no tests). A fixed non-root user (uid 10001), `ENVIRONMENT=production` as the image's default (so the unauthenticated `/api/v1/demo/` routes are not mounted unless Compose asks for `local`) and a `HEALTHCHECK` on `/api/v1/health` using Python's standard library. Base images are pinned by tag and digest |
| `.gitignore`, `.gitattributes` | so that a repository made from this folder never commits `.env` or `.venv`, and keeps `start.sh` and the Dockerfile on LF endings |
| `.dockerignore` | excludes everything, then lets back in only what the image needs: `.env`, `tests/`, `starter/`, `.git` and friends can never reach the image |
| `scripts/start.sh` | the container's start command: `alembic upgrade head`, then `exec uvicorn ... --host 0.0.0.0 --port 8000 --no-proxy-headers`. LF line endings (`.gitattributes` keeps them), and the image sets the executable bit itself, whatever the host's file mode |
| `compose.yaml` | a new service `api`, built from the Dockerfile, waiting for a healthy `db` and `notify`, reaching them as `db` and `notify` (not `localhost`), published on `127.0.0.1:${API_PORT:-8000}` only, with a healthcheck; named volumes for `exports/` and `outbox/` so the non-root user can write |
| `.github/workflows/ci.yml` | the pipeline: `lint` (ruff), `test` (Postgres service container, `uv run pytest` with the coverage gate, the contract check), `build` (needs both; builds the image with Buildx and a layer cache; on a push to `main` pushes `ghcr.io/<owner>/<repo>:<commit sha>` and `:latest`; on a pull request it builds without pushing) |
| `render.yaml` | a Render Blueprint: a web service from the published image plus a managed Postgres; no secrets in it |
| `scripts/show_workflow.py` | prints the workflow's jobs, what each needs and the actions it uses (`uv run python -m scripts.show_workflow`) |
| `deploy/README.md` | step-by-step Render deployment, what changes for a real one, two lines each on Fly.io and AWS |
| `app/config.py` | a `postgres://` or `postgresql://` `DATABASE_URL` (what hosting services hand out) gets the `+asyncpg` driver; tested in `tests/unit/test_settings_and_cors.py` |
| `lab.toml` | `mode = "compose"`: the repository's check starts the whole stack with `docker compose up -d --build --wait` |

Small clean-ups so the new `lint` job passes: two over-long lines (`app/api/v1/router.py`, `scripts/contract_check.py`) and six files
`ruff format` had never touched.

## How it works

- **Multi-stage.** Installing needs uv, a package cache and (sometimes) compilers; running needs none of it. The build stage makes
  `/opt/venv`; the run stage copies only that folder and the code. Same Python image in both, so the venv's interpreter path is valid.
  `--locked` fails the build if `uv.lock` does not match `pyproject.toml`; `--no-dev` leaves out pytest and ruff.
- **A small context.** `.dockerignore` starts with `*`. A file is in the build only if a `!` line names it, so a new secret file does
  not leak by being forgotten.
- **Non-root.** `USER 10001`. The folders the app writes to (`/srv/exports`, `/srv/outbox`) are created and handed to that user in
  the image; Compose mounts named volumes over them, which start with that ownership.
- **Migrate, then serve.** `start.sh` applies the migrations before it starts the server and `exec`s uvicorn so the server is
  process 1 and receives `docker stop`'s signal. Two containers starting at once would race on the migrations; that is a topic for
  a bigger deployment.
- **`--no-proxy-headers` stays.** Lab 13's decision holds: the address the rate limiter sees is the connection's. Behind a proxy you
  trust, `deploy/README.md` shows what to change.
- **`SECRET_KEY`.** Compose takes it from the environment or `.env`, and falls back to the fake development value so that
  `docker compose up` works on a fresh clone. A real deployment sets a real one (`deploy/README.md`).
- **The workflow lives in the lab folder only so you can read it.** **GitHub never runs a workflow from a sub-folder**: it looks for
  `.github/workflows/*.yml` at the **repository root**. To use `ci.yml`, copy this folder's contents into a new repository (so that
  `.github/workflows/ci.yml` is at its root) and push it. The repository this course lives in has its own workflow
  (`.github/workflows/checks.yml`) that publishes nothing.

## Start it

Copy the settings file (PowerShell: `Copy-Item .env.example .env`; bash or zsh: `cp .env.example .env`). Then, **everything in
containers** (the new default):

```
docker compose up -d --build --wait
docker compose exec api python -m app.seed
```

`http://127.0.0.1:8000/docs` is the API; the log (`docker compose logs api`) shows the migrations running and then uvicorn starting.
Check what the image is: `docker compose exec api id -u` prints `10001`, `docker compose images api` its size. If a port is taken, set
`API_PORT`, `DB_PORT` or `NOTIFY_PORT` in `.env`.

**The way of the earlier labs still works**: only the dependencies in containers, the API on your machine with auto-reload:

```
docker compose up -d --wait db notify
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --no-proxy-headers
```

(Do not run both at once on the same port.) `uv run pytest` runs the suite on your machine against the `db` container, as before; it
needs `docker compose up -d --wait db` and nothing else. About 174 pass, coverage about 98% (the gate is 85%).

## See it working

- `docker compose ps`: `api`, `db` and `notify` all `healthy`.
- `docker compose exec api sh -c "ls -A /srv"`: `alembic.ini app exports migrations outbox scripts`. No `.env`, no `tests`, no `starter`.
- Build the image the lazy way and compare (the repository's run-sheet does this on camera):

```
docker build -f Dockerfile.naive -t task-api-naive .
docker images
```

  (`Dockerfile.naive` is not in this folder; the run-sheet types it: one stage, `COPY . .`, `uv sync`, running as root.)
- `uv run ruff check .` and `uv run ruff format --check .`: what the `lint` job runs.
- Run the repository's own check from the repository root:

```
uv run --project checks pytest checks/test_lab_18.py -v
```

  It starts the stack, checks the migrations, the non-root user, the image's contents, an export made and downloaded inside the
  container, the workflow, the Blueprint, and runs this lab's suite.

## Reset

`docker compose down -v` stops everything and deletes the database and the exports volume. `docker compose build --no-cache api`
rebuilds the image from scratch.

## starter/

Copy it over the lab 17 folder before you start; nothing in it changes what the API does.

| File | What it is |
|---|---|
| `starter/.dockerignore` | allow-list for the build context |
| `starter/.gitignore`, `starter/.gitattributes` | what a repository made from this folder must not commit (`.env`, `.venv`), and LF endings for the files that run in Linux containers |
| `starter/scripts/start.sh` | migrate, then start uvicorn |
| `starter/.github/workflows/ci.yml` | the workflow without its `build` job: triggers, permissions, `lint` and `test` |
| `starter/render.yaml` | the Render Blueprint |
| `starter/deploy/README.md` | the deployment guide |
| `starter/scripts/show_workflow.py` | prints the workflow's jobs and what each needs |
