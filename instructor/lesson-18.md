# Lesson 18: Docker, CI/CD and cloud deployment

## Outcome

The student can put the API in a container and let a pipeline vouch for it. A multi-stage `Dockerfile` (uv installs the locked, non-dev dependencies into a virtual environment; the final image holds only that and the application, runs as a non-root user and checks its own health) is started by a new `api` service in Compose, so `docker compose up -d --build --wait` brings up the API, the database and the stand-in with the migrations applied. A GitHub Actions workflow lints, tests against a Postgres service container and builds the image, and publishes it to `ghcr.io` only from `main`. A Render Blueprint and a deployment guide are ready, and a hosting service's `postgres://` database URL is accepted. They have compared the image with a naive single-stage one, seen why a failing test stops the build, and know that nothing is deployed until they decide to.

## Before recording

- Start folder: a copy of `labs/lab-17-external-api-integration` (suggested name `task-api`; copy the folder, leave out `.venv` and `starter`; `.env.example` to `.env`). The reference end state is `labs/lab-18-docker-cicd-deploy`; keep it open in a second window. `lab.toml` is the repository check's configuration and is not part of what you build.
- Eight starter files, from `labs/lab-18-docker-cicd-deploy/starter/`, copied in before you start recording (the folder tree keeps its shape; copy the contents, including the files that start with a dot). Say what they are when you copy them; none is typed, and none changes what the API does.
  - `starter/.dockerignore`: an allow-list: `*` excludes everything, then `!app/`, `!migrations/`, `!alembic.ini`, `!pyproject.toml`, `!uv.lock` and `!scripts/start.sh` let back in only what the image needs. `.env`, `tests/` and `starter/` can never reach an image.
  - `starter/scripts/start.sh`: the container's start command: `alembic upgrade head`, then `exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers`. Lab 13's decision stays; a comment says where `deploy/README.md` explains the proxy case.
  - `starter/.gitignore` and `starter/.gitattributes`: what a repository made from this folder must not commit (`.env`, `.venv`) and LF endings for `*.sh`, the Dockerfile and YAML, so a Windows checkout cannot break `start.sh`.
  - `starter/.github/workflows/ci.yml`: the workflow without its `build` job: triggers (push to `main`, pull requests), read-only `permissions`, concurrency, and the jobs `lint` (ruff) and `test` (Postgres service container, `uv sync --locked`, `uv run pytest`, the contract check).
  - `starter/scripts/show_workflow.py`: prints the workflow's jobs, what each needs and the actions it uses; the See of steps 8 and 9.
  - `starter/render.yaml`: the Render Blueprint: a web service from an image plus a managed Postgres, `healthCheckPath`, `SECRET_KEY` generated, `DATABASE_URL` from the database's `connectionString`, `ENVIRONMENT=production`, and `NOTIFY_BASE_URL` and `CORS_ORIGINS` left for you. No secrets in it. Show it, do not read it.
  - `starter/deploy/README.md`: the step-by-step Render guide, what to change for a real deployment, and two lines each on Fly.io and AWS.
- Typed by hand: 105 lines on camera in the walkthrough and 7 in "Break it on purpose" (6 for `Dockerfile.naive`, 1 for the failing assertion; 112 in all). `python tools/typed_lines.py 18` counts 137 for the walkthrough: the other 32 are written by `ruff format` in step 7, not typed. Per step: build stage 7 (step 2), run stage 18 (step 3), the `api` service 17 + 12 (steps 4 and 5), test 10 and validator 8 (step 6), two long lines 3 (step 7), the `build` job 14 + 16 (steps 8 and 9), nothing in steps 1 and 10.
- **The demo repository (step 10) is created under your own GitHub account, private, and deleted afterwards.** Before recording, delete the previous one: `gh repo delete task-api-demo --yes` (once: `gh auth refresh -h github.com -s delete_repo`), and its package: `gh api -X DELETE user/packages/container/task-api-demo` (needs the `delete:packages` scope). Check that `gh auth status` shows you signed in and that GitHub Actions is allowed for private repositories on your plan. Nothing in the repository course creates the demo repository or pushes an image: it is done only on camera, by you. After recording delete the repository and the package again.
- Docker Desktop must be running; the images `postgres:18` and `python:3.13.3-slim-bookworm` pulled, and `ghcr.io/astral-sh/uv:0.13.10` (the first build pulls it). Ports 8000, 5432 and 8100 free (or `API_PORT`, `DB_PORT` and `NOTIFY_PORT` in `.env`). First terminal: logs and the server; second: everything else.
- Reset: `docker compose down -v`, delete the folder you recorded in and make a fresh copy of lab 17 with the starter files in place. `docker image prune` removes the images the walkthrough built.
- On screen: editor with the folder tree open (dotfiles visible), two terminals, Docker Desktop's image list for the size comparison, GitHub in a browser for step 10.
- Rehearse the lab once on Windows (PowerShell) with Docker running, including both Break it items, then run the finished lab's check: `uv run --project checks pytest checks/test_lab_18.py -v` from the repository root (about two minutes: it builds the image, starts the stack on free ports, checks migrations, the non-root user, the image's contents, an export inside the container, the workflow and the Blueprint, and runs this lab's suite).
- **Not rehearsed by the preparing agent** (it must not create repositories or push images): everything in step 10, and the second Break it item (the failing test in the pipeline). Rehearse both yourself once, with a throw-away private repository, before recording.

## Opening

- "'Works on my machine' is not a deployment strategy."
- Today our API runs because we installed the right Python, the right packages and started the right services by hand. Another machine has none of it.
- What would we need to say, exactly? A file that says it: an image. A pipeline that proves it on every push, on a machine nobody tuned.
- Plan: a Dockerfile, the API as a Compose service, the pipeline, and the files for a cloud host. We deploy nothing today.

## Concepts

- Image and container: a recipe frozen, a process started from it. Keyword: reproducible.
- Layers: each instruction is cached; put what changes least first. Keyword: cache order.
- Multi-stage: build tools in one stage, only the result in the last. Keyword: leave the toolbox behind.
- Pinning: a base image by tag and digest; `uv sync --locked` from `uv.lock`. Keyword: same bytes every time.
- Non-root: a fixed uid, nothing writable except where we say. Keyword: least privilege.
- `.dockerignore` as an allow-list: `*` first. Keyword: what never ships.
- Health and start: `HEALTHCHECK`, migrate then `exec` the server. Keyword: process 1.
- Compose: services find each other by name, `depends_on` healthy. Keyword: `db`, not `localhost`.
- CI: lint, test, build; `needs`; `permissions`; `GITHUB_TOKEN`. Keyword: red stops the line.
- Deploy: an image plus env vars plus a database URL; `production` is a label. Keyword: twelve factors, no secrets in files.

## Lab walkthrough

Start in the copied lab 17 folder with the eight starter files and `.env` in place. In the first terminal run `docker compose up -d --wait db notify`, `uv run alembic upgrade head` and `uv run uvicorn app.main:app --reload --no-proxy-headers`; leave it running until step 4. The second terminal is for everything else. After step 4 the API runs in a container, and the first terminal shows its log.

1. What we have, and what the starter gives (0 lines).
   - **Type:** nothing. In the second terminal `curl http://127.0.0.1:8000/api/v1/health`. Open the starter files in the editor in turn: `.dockerignore`, `scripts/start.sh`, `.github/workflows/ci.yml` (two jobs so far), `render.yaml`, `deploy/README.md`.
   - **Say:** "everything runs, by hand."
   - **See:** `{"status":"ok"}` from the API on the host. `.dockerignore` starts with `*` and lets back in only the application, so no `.env`, no `tests/`.
2. The Dockerfile, build stage (7 lines).
   - **Type:** new file `Dockerfile`: a comment (stage 1, build: the locked dependencies into a virtual environment), `FROM python:3.13.3-slim-bookworm@sha256:...` with `AS build` (copy the tag and digest from `notification_service/Dockerfile`), `COPY --from=ghcr.io/astral-sh/uv:0.13.10@sha256:... /uv /usr/local/bin/uv` (digest from the reference file), `ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never`, `WORKDIR /srv`, `COPY pyproject.toml uv.lock ./` and `RUN uv sync --locked --no-dev --no-install-project` (save).
   - **Say:** "the toolbox stays here."
   - **See:** `docker build --target build -t task-api:build .` ends with `naming to docker.io/library/task-api:build`; run it again and every step says `CACHED`. Say why the lock file is copied before the code: edit `app/main.py`, build again, and the slow `uv sync` layer is still cached.
3. The Dockerfile, run stage (18 lines).
   - **Type:** a comment (stage 2, run), the same `FROM` without `AS`; `ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1`; `ENV ENVIRONMENT=production` on its own line; one `RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app` that also `mkdir`s `/srv/exports` and `/srv/outbox` and `chown`s them to `app` (three lines joined with `\`); `WORKDIR /srv`; `COPY --from=build /opt/venv /opt/venv`; `COPY alembic.ini ./`, `COPY migrations ./migrations`, `COPY app ./app`, `COPY --chmod=0755 scripts/start.sh ./scripts/start.sh`; `USER 10001`, `EXPOSE 8000`; the `HEALTHCHECK` with `--interval=10s --timeout=3s --start-period=20s --retries=5` and `CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')"]` on its own line; `CMD ["scripts/start.sh"]` (save).
   - **Say:** "only what runs."
   - **See:** `docker build -t task-api .` finishes; `docker images task-api` shows `216MB` for `task-api:latest` and `334MB` for the build stage you made before: the build stage's cache and tools are left behind. Say why `--chmod=0755`: a Windows checkout has no executable bit, and the image must not depend on it.
4. The `api` service, first half (17 lines).
   - **Type:** stop the server in the first terminal (Ctrl+C), then `docker compose down -v` so the database starts fresh. In `compose.yaml`, directly under `services:`: `api:` and a comment, `build: .`, `depends_on:` with `db:` and `condition: service_healthy`, then `notify:` and the same condition; `environment:` with a comment (the other containers are reached by service name, not `localhost`) and the keys `DATABASE_URL: postgresql+asyncpg://taskapi:taskapi@db:5432/taskapi`, `NOTIFY_BASE_URL: http://notify:8000`, `ENVIRONMENT: ${ENVIRONMENT:-local}`, two comments (the fake development key, so a fresh clone starts; a real deployment sets a real one; the default is a public fake for local use only) and `SECRET_KEY: ${SECRET_KEY:-change-me-this-is-a-fake-dev-key-0000}`, and `CORS_ORIGINS: ${CORS_ORIGINS:-}` (save).
   - **Say:** "db, not localhost."
   - **See:** `docker compose up -d --build --wait` ends with `api-1 Healthy`; `docker compose logs api` shows `Running upgrade  -> 0001, initial` through `0005 -> 0006, task exports`, then `Uvicorn running on http://0.0.0.0:8000`; `docker compose exec api id -u` prints `10001`. The port is not published yet: `curl http://127.0.0.1:8000/api/v1/health` is refused.
5. The `api` service, second half (12 lines).
   - **Type:** in the same service: `ports:` with `- "127.0.0.1:${API_PORT:-8000}:8000"`, `volumes:` with `- exports:/srv/exports` and a comment (written by the non-root user of the image) and `- outbox:/srv/outbox`, and a `healthcheck:` with the `test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')"]`, `interval: 2s`, `timeout: 3s` and `retries: 30`; at the bottom, under `volumes:`, `exports:` and `outbox:` (save).
   - **Say:** "published on loopback only."
   - **See:** `docker compose up -d --wait` recreates only `api`; `curl http://127.0.0.1:8000/api/v1/health` prints `{"status":"ok"}`. Then `docker compose exec api python -m app.seed` and `uv run python -m scripts.finish_task`: `PATCH answered 200 in 0.0x s` and `calls=1 received=1`. The container reached the stand-in by its service name. Open `http://127.0.0.1:8000/docs`: it is the whole API, and `docker compose exec api sh -c "ls -A /srv"` lists `alembic.ini app exports migrations outbox scripts` and nothing else.
6. Render hands out another database URL (18 lines).
   - **Type:** at the end of `tests/unit/test_settings_and_cors.py` (save after each): `@pytest.mark.parametrize("scheme", ["postgres", "postgresql"])`, `def test_a_hosting_services_database_url_gets_the_async_driver(monkeypatch: pytest.MonkeyPatch, scheme: str):` (the parameters go on their own line, as `ruff format` will want), a `monkeypatch.setenv("DATABASE_URL", f"{scheme}://user:secret@dpg-host:5432/appdb")` and the assert that `settings().database_url` equals `"postgresql+asyncpg://user:secret@dpg-host:5432/appdb"`; then `def test_a_url_that_already_names_the_driver_is_left_alone(monkeypatch: pytest.MonkeyPatch):` with `url = "postgresql+asyncpg://taskapi:taskapi@db:5432/taskapi"`, `monkeypatch.setenv("DATABASE_URL", url)` and `assert settings().database_url == url`. Then in `app/config.py`, above `build_database_url`: `@field_validator("database_url")`, `@classmethod`, `def use_the_async_driver(cls, value: str | None) -> str | None:`, a docstring (hosting services hand out `postgres://` or `postgresql://` URLs; this app needs asyncpg), `for plain in ("postgres://", "postgresql://"):`, `if value is not None and value.startswith(plain):` and `return "postgresql+asyncpg://" + value.removeprefix(plain)`, and `return value` (save).
   - **Say:** "their URL, our driver."
   - **See:** run the tests after the first save: `uv run pytest tests/unit/test_settings_and_cors.py -k "hosting or driver" --no-cov -p no:randomly -q` prints `2 failed, 1 passed, 9 deselected`; after the validator, `3 passed, 9 deselected`. Open `render.yaml`: `connectionString` becomes `DATABASE_URL`, with no driver in it, and say that this is why the app, not the Blueprint, adds it.
7. Lint: what the pipeline would say (3 lines typed, 32 written by the tool).
   - **Type:** `uv run ruff check .`: two errors for lines over 100 characters. In `app/api/v1/router.py` move the comment of the `exports` line onto its own line above it (comment: `# literal paths before parameter paths: /tasks/exports, then /tasks/{task_id}`), and in `scripts/contract_check.py` shorten the docstring of `odd_response_keys` to `"""Response keys that are not a status code ("default", "4XX"); not comparable."""` (save each). Then `uv run ruff format .`.
   - **Say:** "the machine says no."
   - **See:** the first `ruff check` prints `Found 2 errors.`; after the edits `All checks passed!`; `ruff format .` prints `6 files reformatted, 77 files left unchanged` (formatting nobody had applied yet); `uv run ruff format --check .` then ends with `already formatted`. `uv run pytest -q` still ends with `174 passed` (the database container is up). This is exactly what the `lint` job will run.
8. The pipeline, build job, first half (14 lines).
   - **Type:** at the end of `.github/workflows/ci.yml`: `  build:`, `needs: [lint, test]` with a comment (a red lint or test job stops here), `runs-on: ubuntu-latest`, `permissions:` with `contents: read` and `packages: write` and a comment (only this job may publish to ghcr.io), `steps:` with `- uses: actions/checkout@v7`, `- uses: docker/setup-buildx-action@v4` and `- uses: docker/login-action@v4` with `if: github.event_name == 'push' && github.ref == 'refs/heads/main'` and `with:` of `registry: ghcr.io`, `username: ${{ github.actor }}` and `password: ${{ secrets.GITHUB_TOKEN }}` (save).
   - **Say:** "needs means in order."
   - **See:** `uv run python -m scripts.show_workflow` prints `lint: needs nothing`, `test: needs nothing`, `build: needs lint, test` and the actions of `build`, none of them on a floating branch name. Say why the login is conditional: a pull request must not need, and cannot always get, write access to the registry.
9. The pipeline, build job, second half (16 lines).
   - **Type:** under `steps:`: `- id: meta`, `uses: docker/metadata-action@v6`, `with:`, `images: ghcr.io/${{ github.repository }}`, `tags: |` with `type=sha,prefix=,format=long` and `type=raw,value=latest,enable={{is_default_branch}}`; then `- uses: docker/build-push-action@v7`, `with:`, `context: .`, `push: ${{ github.event_name == 'push' && github.ref == 'refs/heads/main' }}`, `tags: ${{ steps.meta.outputs.tags }}`, `labels: ${{ steps.meta.outputs.labels }}`, `cache-from: type=gha` and `cache-to: type=gha,mode=max` (save).
   - **Say:** "a push to main publishes."
   - **See:** `uv run python -m scripts.show_workflow` now lists `docker/metadata-action@v6` and `docker/build-push-action@v7`; `docker build -t task-api:ci .` finishes in seconds, every step `CACHED`: that is the last step of the job, on your machine. Say the tags: the commit SHA on every push to `main`, `latest` only there; a pull request builds and publishes nothing.
10. The demo repository (0 lines). **Not rehearsed by the preparing agent: create it on camera under your own account, private.**
   - **Type:** nothing typed in the folder; in the second terminal `git init -b main`, `git add .`, `git commit -m "Task API with Dockerfile and CI"` and `gh repo create task-api-demo --private --source . --push`. Then `gh run watch`, and open the repository's Actions tab and, afterwards, its Packages (`https://github.com/<you>?tab=packages`).
   - **Say:** "now GitHub runs it."
   - **See:** the workflow starts by itself on the push to `main`: `lint` and `test` run side by side (the Postgres service container is the `postgres` entry in the log of `test`), `build` waits and then runs; all three green, and the package `task-api-demo` appears with the tags `latest` and the full commit SHA (the bare 40 characters, no prefix). Say the file only ran because `.github/workflows/ci.yml` is at the root of this new repository: in the course repository it sits in a lab folder, where GitHub never runs it. Say nothing was deployed: `deploy/README.md` is the next, deliberate step.

## Break it on purpose

- A naive image. Create `Dockerfile.naive`: `FROM python:3.13.3-slim-bookworm`, `RUN pip install uv`, `WORKDIR /srv`, `COPY . .`, `RUN uv sync` and `CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0"]` (6 lines). Run `docker build -f Dockerfile.naive -t task-api-naive .`, then `docker images task-api-naive` and `docker images task-api`. Say: "one stage, everything in." In the preparing run the naive image was `294MB` and the multi-stage one `216MB` (both uncompressed sizes as Docker lists them; check yours). And it is not only size: `docker run --rm task-api-naive id -u` prints `0` (root), `docker run --rm task-api-naive ls /srv/.venv/bin` lists `pytest` and `ruff` (dev tools in a production image), and it carries uv, where `docker run --rm task-api ls /opt/venv/bin` has neither. Delete `Dockerfile.naive` afterwards (without `.dockerignore` it would also have copied `.env` and `tests/`: say it, do not do it).
- A failing test in the pipeline (1 line, **in the demo repository, live**). In `tests/test_health.py` change the expected status in one assertion so it fails (`"ok"` to `"fine"`), commit, `git push`, `gh run watch`. Say: "red stops the line." `lint` and `test` run in parallel and `test` fails; `build` shows as skipped, because it `needs` both: no image is built, nothing new reaches the registry. Fix the assertion, push again, and the pipeline goes green. The preparing agent could not run this (it must not touch GitHub): it is explained from the `needs` line only, and the instructor shows it live.

## Recap and next lesson

- An image is the recipe frozen: multi-stage, pinned, non-root, only what runs, a health check, migrate then serve.
- Compose runs the API beside its dependencies, by service name; the host-run way of the earlier labs still works.
- The pipeline is lint, test, build with `needs`; it publishes only from `main`, with a token that exists for one run.
- Deploying is a decision: an image, environment variables and a database URL, and no secret in a file.
- Next: lesson 19, caching and observability: Redis in the same Compose file, structured logs and metrics, and the readiness route the contract promised.

## Timing

- Opening: 2 min
- Concepts: 8 min
- Lab walkthrough: 15 min
- Break it on purpose: 4 min
- Recap and next lesson: 2 min
