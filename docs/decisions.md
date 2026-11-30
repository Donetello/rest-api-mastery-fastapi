# Design decisions

The choices below were not fixed by the course owner. Each was built as the
recommended pick; a switch is cheap if the client's content calls for another variant.

| Choice | Variants | Pick and reason | What happened during the build |
|---|---|---|---|
| Database access style | (a) async SQLAlchemy 2.0 with asyncpg; (b) sync SQLAlchemy 2.0 with psycopg 3 | **(a)**. Lesson 5 teaches async; an async API on a blocking driver is the classic mistake an expert course should not model. Cost: slightly harder test setup. | Built as picked, in every lab from 7 on (asyncpg 0.32). The session dependency is declared with `scope="function"` so the commit happens before the response is sent; the harder test setup the pick predicted was real, and lab 15 solves it with an outer transaction plus a savepoint per test. |
| Dependency tooling | (a) uv with `pyproject.toml`; (b) pip, venv and `requirements.txt` | **(a)**, with a pinned `requirements.txt` exported beside it so students without uv are not blocked. | Built as picked: every lab from 4 on has `pyproject.toml`, `uv.lock` and a `requirements.txt` exported with `--no-dev`. The Docker image of lab 18 installs from the lock file with uv. |
| Token and password libraries | (a) PyJWT plus pwdlib (Argon2); (b) python-jose plus passlib (bcrypt) | **(a)**. It is what current FastAPI documentation uses; (b) is poorly maintained. | Built as picked: PyJWT 2.15.1 with HS256 access tokens of 15 minutes, and pwdlib with Argon2id (lab 11). No change. |
| Refresh tokens | (a) stored server-side (hashed), rotated on use, revocable; (b) stateless JWT refresh tokens | **(a)**. Log-out and theft detection are impossible to teach honestly with (b). | Built as picked: opaque tokens stored as SHA-256 hashes, rotated on every use; a replayed token revokes all of that user's sessions (lab 11). |
| Rate limiting (lesson 13) | (a) small hand-written limiter as a FastAPI dependency, in memory first, Redis in lesson 19; (b) slowapi library; (c) fastapi-limiter (needs Redis from the start) | **(a)**. Building it teaches the algorithm, has no third-party risk, and gives lesson 19 a natural upgrade. | Built as picked: a fixed-window limiter written by hand in lab 13 (login per IP address, `/tasks` per user) and a Redis-backed one with a Lua script in lab 19. If Redis is down the API limiter fails open and the login limiter fails closed. |
| Pagination style | (a) limit/offset with a metadata envelope; (b) cursor-based; (c) page-number | **(a)** built, with (b) explained in the run-sheet as the scale-up path. | Built as picked in lab 13: `items`, `total`, `limit`, `offset`, filters and a whitelisted `sort`. Cursor pagination is explained in the run-sheet only. |
| Background work (lesson 14) | (a) FastAPI BackgroundTasks only; (b) ARQ worker on Redis; (c) Celery | **(a)**. Redis does not appear until lesson 19. The run-sheet explains where (a) stops being enough. | Built as picked in lab 14: `BackgroundTasks` for the welcome e-mail and for CSV exports, which open their own database session. The run-sheet shows where this stops being enough. |
| External API (lesson 17) | (a) a small fake "notification service" shipped in the repo and run locally; (b) a free public API (for example public holidays, to flag due dates); (c) a real e-mail provider sandbox | **(a)**. Nothing can be down on recording day, and failure cases (slow, erroring) can be switched on deliberately. | Built as picked: a stand-in notification service in its own container, with a control endpoint to make it fail or answer slowly. The client has explicit timeouts, three attempts and never retries a 4xx. |
| Cloud host (lesson 18) | (a) Render; (b) Fly.io; (c) AWS (ECS or App Runner) | **(a)** as the documented target: simplest path from a Docker image to a public URL. The image and pipeline are host-neutral, so switching costs one config file. Most likely to be overridden by the client. | Built as picked, as documentation only: a Render Blueprint (`render.yaml`) and a deployment guide. Nothing was deployed during the build, and the pipeline's registry and hosting steps were never run, because they need the instructor's own accounts. |
| Observability (lesson 19) | (a) structured JSON logs, request IDs, Prometheus-style metrics endpoint, health probes; (b) full OpenTelemetry tracing with a collector | **(a)**. It fits in one lesson; (b) is mentioned as the next step. | Built as picked in lab 19: JSON logs with a request id, Prometheus-style `/metrics`, and `/health/ready` next to the liveness route. `/metrics` has no authentication; the deployment guide says to keep it off the public network. |
| Tests' database | (a) real PostgreSQL in Docker, each test rolled back; (b) SQLite in memory | **(a)**. Testing against a different database than production is a habit not worth teaching. | Built as picked in lab 15: a real PostgreSQL database `taskapi_test`, migrated once per run, every test in a rolled-back transaction; the suite refuses any database name that does not end in `_test`. |
| End-to-end validation (lesson 20) | (a) Postman collection run headlessly with Newman in Docker; (b) Schemathesis contract fuzzing; (c) hand-written smoke script | **(a)**, because Postman is in the client's stack list. | Built as picked in lab 20: a Newman collection (77 assertions in 34 requests) run in a pinned Docker image, started by `scripts/validate.py` together with the lab's tests, the contract check and ruff. |
| Run-sheet style | (a) prompts and key phrases; (b) verbatim script | **(a)**, per the conversational requirement. | Built as picked. Run-sheets are prompts and key phrases; each walkthrough step has a Type, a Say (one short phrase) and a See (something the instructor can show). |
| Repository name | (a) `rest-api-mastery-fastapi`; (b) `task-api-course-labs`; (c) keep the folder name `poc-instructor-for-recording-training` | **(a)**. It is the name the client will read. | The GitHub repository is `rest-api-mastery-fastapi`, as picked. A local clone can have any folder name. |
| Python version | (a) 3.13; (b) 3.12 | **(a)**, provided every pinned dependency supports it at build time; otherwise (b). | Built as picked: every pinned dependency supports 3.13, so no lab falls back to 3.12. |

## What changed during the build

These were not among the 15 choices. They came up while building and each is in the code.

- **Default hosts are `127.0.0.1`, not `localhost`.** Windows resolves `localhost` to `::1` first, the services listen on IPv4, and
  short timeouts then misfire. The database default (from lab 7), the notification default (from lab 17), the Redis URL (lab 19), `.env.example`, Compose and the docs use `127.0.0.1`,
  and Compose publishes every port on the loopback address only. Measured on the build machine with asyncpg: a first connection took about 2.06 s with
  `localhost` and 0.01 s with `127.0.0.1`, so the fix was back-ported to labs 7 to 18 in the final fix wave. `localhost` remains only in browser-side
  values: the example CORS origins and the Postman `baseUrl`.
- **The contract moved to version 1.1.0 in lab 16.** Lab 3's contract (1.0.0) forgot the 429 and 422 responses. Lab 16's copy,
  `contract/openapi.yaml`, adds them (see its `CHANGELOG.md`), and `scripts/contract_check.py` compares it with the generated
  `openapi.json` strictly in both directions: operations, statuses and schema property names. `contract/pending.txt` lists
  operations promised but not built yet; it is empty from lab 19.
- **uvicorn runs with `--no-proxy-headers` from lab 13.** Nothing in front of the API is trusted to say who the client is, and the
  login limiter counts per IP address. It is in the READMEs, the run-sheets, `lab.toml` and, in the container, `scripts/start.sh`.
- **`/health` returns only `{"status":"ok"}`.** Lab 16 trimmed the earlier body (which also named the app and environment) to the contract's `HealthStatus`.
  Whether the database and Redis answer is a separate route, `/health/ready`, added in lab 19.
- **Lab 20's `validate.py` uses its own Compose project.** Its name is `task-api-validate`, or `VALIDATE_PROJECT_NAME` if set, and the
  shell's `COMPOSE_PROJECT_NAME` is ignored, so its `down --volumes` can only remove what it started and never the stack you develop in.
- **The demo seed is switched on only by `compose.yaml`.** `scripts/start.sh` seeds the demo users only when `SEED_DEMO_DATA=true`.
  Compose sets it; the image's default is off and so is `render.yaml`, so a real deployment never gets accounts with a public password.
