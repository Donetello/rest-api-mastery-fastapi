# Lab 20: complete and validate

The Task Management API is finished: lab 19's code, unchanged except that the container can seed its own demo users. This lab does
not add a feature. It **proves** the whole thing, without clicking a button: one command starts the stack, one command checks all
of it (the lab's tests, the contract, a 77-assertion end-to-end run, ruff), and a checklist shows, for each of the ten OWASP API
risks, the code that closes it and the test that would notice if it stopped being closed.

Docker Desktop (or Docker Engine with the Compose plugin) must be running. Running the checks from your own machine also needs
[uv](https://docs.astral.sh/uv/); running the API and the end-to-end collection needs nothing but Docker.

## Start it

```
docker compose up -d --build --wait
```

That builds the image, starts Postgres, Redis, the notification stand-in and the API (which applies the migrations and, because
Compose says so, seeds the demo users), and returns when every service is healthy. Then open `http://127.0.0.1:8000/docs`.
Copy `.env.example` to `.env` first only if a port is taken (PowerShell: `Copy-Item .env.example .env`; bash or zsh:
`cp .env.example .env`), then change `API_PORT`, `DB_PORT`, `NOTIFY_PORT` or `REDIS_PORT` in it.

### The seeded users

Every demo account has the same fake password, `Password123!`. It is public and for local use only: the image does **not** seed
unless `SEED_DEMO_DATA=true`, only `compose.yaml` sets it, and `render.yaml` does not.

| E-mail | Role | Tasks |
|---|---|---|
| `alice@example.com` | user | 5 |
| `bob@example.com` | user | 5 |
| `admin@example.com` | admin | 2 |

Sign in with `POST /api/v1/auth/login` (form fields `username` and `password`; the e-mail goes in `username`) or with the lock icon in
`/docs`. `docker compose exec api python -m app.seed` adds anything missing and never doubles a row.

## Prove it

`python scripts/validate.py` is the one command that says whether the whole thing works. It runs seven stages, in this order, and
prints one `PASS` or `FAIL` line for each, with the seconds it took:

```
PASS  stack up and healthy  (11s)
PASS  seed  (2s)
PASS  lab test suite  (36s)
PASS  contract check  (0s)
PASS  e2e collection  (3s)
PASS  ruff  (0s)
PASS  tear down  (2s)
7 of 7 stages passed
```

| Stage | What it does |
|---|---|
| stack up and healthy | checks that the ports are free, then `docker compose up -d --build --wait` in its own Compose project, `task-api-validate` (set `VALIDATE_PROJECT_NAME` to change it; the `COMPOSE_PROJECT_NAME` of your shell is ignored) |
| seed | runs the seed once more in the container and signs in as Alice |
| lab test suite | `uv run pytest` from this folder, against the stack's Postgres and Redis. The production image holds the application only, no pytest, so the suite runs from the very source the image was built from |
| contract check | downloads `/openapi.json` from the **running container** and compares it with `contract/openapi.yaml` in both directions; fails if anything is still in `contract/pending.txt` |
| e2e collection | `docker compose --profile e2e run --rm e2e`: Newman, in a container, runs `e2e/task-api-e2e.postman_collection.json` against the API over the Compose network |
| ruff | `ruff check` and `ruff format --check` |
| tear down | removes the containers, the network and the volumes of its own project, and nothing else |

A failed stage does not stop the next one, so a run reports everything that is wrong. The exit code is 0 only when all seven pass. The
stack is removed however the run ends: after a failure, after Ctrl+C, after a stop signal. The script uses only Python's standard
library, so `python scripts/validate.py` works in PowerShell, bash and zsh (the first stage needs Docker; stages 3, 4 and 6 need `uv` on
the PATH). It publishes on the ports of your `.env`: if one is already taken (your own stack is running) stage 1 fails naming the port, and the stages that need the stack fail with `stack not up` without touching anything, so a run never tests somebody else's API or database. Stop that stack first. It gives the API
more room than its defaults for this run only (`RATE_LIMIT_LOGIN=100`, `RATE_LIMIT_API=1000`): the end-to-end collection signs in four
times, and the API's own limit is five a minute per address. The defaults are not weakened anywhere else.

### Only the end-to-end collection

```
docker compose up -d --build --wait
docker compose --profile e2e run --rm e2e
```

77 assertions in 34 requests: health, register, log in, create two tasks, list, list with filters, read, update, complete, list again
(the cache was told), export, poll until done, download, delete, refresh, log out; then the cases that must be refused (no token, a
wrong password, an unknown e-mail, a duplicate e-mail, an invalid body, **another user's task: read, change, delete**, a bad refresh
token, **reuse of a logged-out refresh token**), each with a problem document. It registers a new e-mail address on every run, so it
passes again against the same database. It signs in four times, and the default login limit is five a minute: to run it twice within
a minute, start the stack with `RATE_LIMIT_LOGIN=100` in the environment (PowerShell: `$env:RATE_LIMIT_LOGIN = "100"`; bash:
`export RATE_LIMIT_LOGIN=100`) and run `docker compose up -d --wait api` again.

To change it, import `e2e/task-api-e2e.postman_collection.json` and `e2e/docker.postman_environment.json` into Postman (set `baseUrl` to
`http://127.0.0.1:8000/api/v1` when you run it from your machine).

## Tests

```
docker compose up -d --wait db redis
uv sync
uv run pytest
```

Needs the database `taskapi_test` (created for you) and **Redis database 15**, which the tests empty. 275 tests pass, coverage
about 98% (the gate is 85%). `tests/test_security_checklist.py` fails if a row of `SECURITY-CHECKLIST.md` names a file or a test that
does not exist, and `tests/unit/test_run_stages.py`, `tests/unit/test_validate.py`, `tests/unit/test_validate_project.py` and `tests/unit/test_validate_stack.py` test the stage runner of `scripts/validate.py`.

## Load test

`docker compose run --rm --no-deps loadtest` runs k6 in a container against the running API. `loadtest/README.md` has the commands for
the runs with the cache off and on, and the numbers (about 230 requests a second without the cache, 400 with it).

## Security

`SECURITY-CHECKLIST.md` is the OWASP API Security Top 10 (2023) with, for every row, the file that closes the risk and the test that
proves it. It ends with the known limits that belong to whoever runs the service (TLS, an unauthenticated `/metrics`, no quota on
registrations).

## Deploying it

`deploy/README.md` explains the container, the health checks, the settings a real deployment must set, and the Render Blueprint
(`render.yaml`); `.github/workflows/ci.yml` is the pipeline that lints, tests and builds the image. Nothing in this lab publishes an image or
creates an account anywhere.

## See it working

- `docker compose ps`: `api`, `db`, `notify` and `redis` all `healthy`.
- `uv run python -m scripts.cache_demo`: the cache, per user (`X-Cache: miss`, then `hit`).
- `uv run python -m scripts.probe api/v1/health/ready`: readiness, naming whatever is down.
- Break something on purpose and run `python scripts/validate.py` again: see `instructor/lesson-20.md`.
- The repository's check: from the repository root, `uv run --project checks pytest checks/test_lab_20.py -v` (about ten minutes: it
  starts the stack twice, once to sign in as Alice and once through `scripts/validate.py`).

## Decisions

- **One command to start means the demo users exist.** Compose passes `SEED_DEMO_DATA=true` to the API container and `scripts/start.sh`
  runs the seed after the migrations when it is `true`. The image itself defaults to off, and so does the Render Blueprint, so a real
  deployment never gets accounts with a public password.
- **`validate.py` has its own Compose project** (`task-api-validate`, or your `VALIDATE_PROJECT_NAME`; never the `COMPOSE_PROJECT_NAME` of your shell, which names the stack you develop in: the script passes `-p` and removes that variable from the environment of every Docker command). Its `down --volumes` therefore
  removes its own database and nothing you were developing in. It never prunes, never removes an image and never touches another
  project's containers or volumes. Run `docker image prune` yourself to reclaim the image it built.
- **The lab's tests run on the host, not in the image.** Putting pytest in the production image would put test tools in production.
  The suite runs from this folder (the image's source) against the stack's real Postgres and Redis.
- **The contract is checked against the running container,** not against a file the build wrote: it is what a client would really
  download. `contract/pending.txt` is empty and the stage fails if it is not.
- **The end-to-end run signs in four times.** The login limiter fails closed and allows five attempts a minute per address; `validate.py`
  raises the limits through Compose settings for its own run instead of weakening a default.
- **Newman is pinned** (`postman/newman:6.1.3-alpine`) and reaches the API as `http://api:8000`, so nothing is installed on your machine
  and no port is published for it.

## Reset

`docker compose down -v` stops everything and deletes the database. `python scripts/validate.py` cleans up after itself; if you stopped it
with `kill -9`, remove its project with `docker compose -p task-api-validate --profile e2e down -v`.

## starter/

Copy it over the lab 19 folder before you start. It holds what is not the point of the lesson; the code the lesson types is
described in `instructor/lesson-20.md`.

| File | What it is |
|---|---|
| `e2e/task-api-e2e.postman_collection.json`, `e2e/docker.postman_environment.json` | the Newman collection (34 requests, 77 assertions) and its environment, whose `baseUrl` is `http://api:8000/api/v1` |
| `scripts/validate.py` | the docstring, the imports and the plumbing (`StageFailed`, `Stage`, `run`, `uv`, `setting`, `fetch`); the runner, the Compose helper, the stages and `main` are typed in the lesson |
| `tests/unit/fake_stages.py`, `tests/unit/test_run_stages.py`, `tests/unit/test_validate.py`, `tests/unit/test_validate_project.py`, `tests/unit/test_validate_stack.py` | the runner's tests, written first (red until the runner, `validate`, the Compose helper and the port check are typed) |
| `tests/test_security_checklist.py`, `tests/test_security_claims.py` | the checklist's test (one red until its last four rows are typed) and the claims no other test makes |
| `SECURITY-CHECKLIST.md` | the table's header, rows API1 to API6 and the known limits |
