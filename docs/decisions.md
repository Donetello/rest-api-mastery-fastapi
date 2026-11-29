# Design decisions

The choices below were not fixed by the course owner. Each was built as the
recommended pick; a switch is cheap if the client's content calls for another variant.

| Choice | Variants | Pick and reason |
|---|---|---|
| Database access style | (a) async SQLAlchemy 2.0 with asyncpg; (b) sync SQLAlchemy 2.0 with psycopg 3 | **(a)**. Lesson 5 teaches async; an async API on a blocking driver is the classic mistake an expert course should not model. Cost: slightly harder test setup. |
| Dependency tooling | (a) uv with `pyproject.toml`; (b) pip, venv and `requirements.txt` | **(a)**, with a pinned `requirements.txt` exported beside it so students without uv are not blocked. |
| Token and password libraries | (a) PyJWT plus pwdlib (Argon2); (b) python-jose plus passlib (bcrypt) | **(a)**. It is what current FastAPI documentation uses; (b) is poorly maintained. |
| Refresh tokens | (a) stored server-side (hashed), rotated on use, revocable; (b) stateless JWT refresh tokens | **(a)**. Log-out and theft detection are impossible to teach honestly with (b). |
| Rate limiting (lesson 13) | (a) small hand-written limiter as a FastAPI dependency, in memory first, Redis in lesson 19; (b) slowapi library; (c) fastapi-limiter (needs Redis from the start) | **(a)**. Building it teaches the algorithm, has no third-party risk, and gives lesson 19 a natural upgrade. |
| Pagination style | (a) limit/offset with a metadata envelope; (b) cursor-based; (c) page-number | **(a)** built, with (b) explained in the run-sheet as the scale-up path. |
| Background work (lesson 14) | (a) FastAPI BackgroundTasks only; (b) ARQ worker on Redis; (c) Celery | **(a)**. Redis does not appear until lesson 19. The run-sheet explains where (a) stops being enough. |
| External API (lesson 17) | (a) a small fake "notification service" shipped in the repo and run locally; (b) a free public API (for example public holidays, to flag due dates); (c) a real e-mail provider sandbox | **(a)**. Nothing can be down on recording day, and failure cases (slow, erroring) can be switched on deliberately. |
| Cloud host (lesson 18) | (a) Render; (b) Fly.io; (c) AWS (ECS or App Runner) | **(a)** as the documented target: simplest path from a Docker image to a public URL. The image and pipeline are host-neutral, so switching costs one config file. Most likely to be overridden by the client. |
| Observability (lesson 19) | (a) structured JSON logs, request IDs, Prometheus-style metrics endpoint, health probes; (b) full OpenTelemetry tracing with a collector | **(a)**. It fits in one lesson; (b) is mentioned as the next step. |
| Tests' database | (a) real PostgreSQL in Docker, each test rolled back; (b) SQLite in memory | **(a)**. Testing against a different database than production is a habit not worth teaching. |
| End-to-end validation (lesson 20) | (a) Postman collection run headlessly with Newman in Docker; (b) Schemathesis contract fuzzing; (c) hand-written smoke script | **(a)**, because Postman is in the client's stack list. |
| Run-sheet style | (a) prompts and key phrases; (b) verbatim script | **(a)**, per the conversational requirement. |
| Repository name | (a) `rest-api-mastery-fastapi`; (b) `task-api-course-labs`; (c) keep the folder name `poc-instructor-for-recording-training` | **(a)**. It is the name the client will read. |
| Python version | (a) 3.13; (b) 3.12 | **(a)**, provided every pinned dependency supports it at build time; otherwise (b). |
