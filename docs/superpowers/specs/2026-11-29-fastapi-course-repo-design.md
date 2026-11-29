# REST API Mastery with FastAPI: instructor repository design

Date: 2026-11-29
Status: awaiting owner approval

## 1. Intent and why

The owner is applying to teach a 20-lesson video course, "REST API Mastery with
FastAPI". The client supplies the course content (slides, lab text); the
instructor teaches it on camera in a conversational YouTube style and performs
every lab live so students can follow along.

This repository is the instructor's complete working solution for that course.
Its first audience is the client: it has to show, before any video exists, that
the owner is an expert who has already built every lab and knows how each
lesson will run on camera. Its second use is practical: the owner records the
20 videos from it.

## 2. Goals, non-goals, anti-goals

**Goals**

- A finished, production-style Task Management REST API (users register,
  authenticate, manage their own tasks) covering every topic in the course
  outline.
- The state of the code at the end of each of the 20 labs, each one runnable on
  its own, so any recording can start from a known-good point.
- An instructor run-sheet for each of the 20 lessons: what to say, what to type,
  in what order, and how to confirm the lab worked.
- A front page that lets the client understand the whole thing in a few minutes.
- An automated check proving that every lab state actually works.

**Non-goals**

- Recording, editing or publishing videos.
- Slides and student handouts. The client says they provide these.
- Deploying to a real cloud account. The repository contains everything needed
  to deploy; pressing the button uses the owner's account and is the owner's
  step.
- Real data. All users, tasks, secrets and e-mail are dummy.

**Anti-goals** (would make this a failure even if it works)

- A lab that can break on camera because of something outside the instructor's
  control (a third-party service being down, a network call, an unpinned
  dependency changing).
- Steps that only work on one operating system. The owner records on Windows 11;
  students will be on Windows, macOS and Linux.
- A lab breakdown so rigid that it has to be rewritten when the client's real
  content arrives. The split of topics into labs here is our reading of the 20
  lesson titles and must be easy to adjust.
- Code that looks like a tutorial toy. The client asked for experts only; the
  final API should be something a senior engineer would be comfortable
  defending.
- Run-sheets written as word-for-word scripts. The posting asks for a
  conversational style; reading aloud kills that.

## 3. Constraints

- Private GitHub repository under the owner's account.
- Technology stack fixed by the course outline: Python, FastAPI, PostgreSQL,
  SQLAlchemy, Pydantic v2, pydantic-settings, Alembic, OAuth 2.0 concepts, JWT,
  Pytest, Postman, OpenAPI, Docker, GitHub Actions, Redis.
- Student prerequisites: programming in C, Java or Python, plus SQL. Python
  itself may be new to some, so code must be plain and readable; no clever
  metaprogramming.
- Where a decision has no data behind it, the owner wants 2–3 variants with a
  recommendation (section 7).
- The only source for course content is the job posting: the overview paragraph
  and the 20 lesson titles. No per-lesson sub-topics exist yet. Topic coverage
  is therefore best-effort against section 5.2, which is the reference until
  the client's content arrives.
- Cross-platform proof (designer's call): the automated checks run on Linux
  only. Windows is covered by the owner rehearsing each lab on their Windows 11
  machine before recording; each run-sheet's "Before recording" section includes
  that rehearsal. macOS is covered by keeping commands shell-neutral.
- Creating the GitHub repository: the owner asked for it, so the builder creates
  it private with the GitHub CLI if the CLI is signed in on this machine, and
  pushes. If it is not signed in, the build ends with local checks passing and a
  one-command handover for the owner; the badge stays unverified until then.

## 4. Approaches considered

| | Approach | Trade-off |
|---|---|---|
| **A (chosen by owner)** | One folder per lab, each a complete runnable copy | Easiest to browse and present; safest to record from. Costs duplication: a fix in lab 8 must be carried into labs 9–20. Controlled by an automated check over all labs. |
| B | One app, one git tag per lab | No duplication, clean history. But viewing a stage needs git checkout, and fixing an early lab means rewriting history and moving every later tag. |
| C | One folder per module (5 checkpoints) | A quarter of the work. But a recording cannot start from the exact end of the previous lab, and "20 hands-on labs" is the course's headline. |

The owner chose A.

Scope choice, also made by the owner: the repository contains the code **and**
the instructor teaching kit (run-sheets), but not student-facing material.

## 5. What gets built

### 5.1 Repository layout

```
README.md                         client-facing front page (5.5)
docs/client-walkthrough.md        10-minute demo order for the first client call
docs/decisions.md                 the variants in section 7, with the pick
labs/
  lab-01-rest-fundamentals/
  lab-02-http/
  ...
  lab-20-final-validation/        the finished API
instructor/
  lesson-01.md ... lesson-20.md   run-sheets (5.4)
  recording-checklist.md          before-you-press-record checklist
checks/                           per-lab automated checks (5.3)
.github/workflows/                runs the checks on every push
```

Folder names for labs follow `lab-NN-short-topic`.

### 5.2 The 20 labs

Labs 1–3 are design labs and produce artefacts rather than the app. Labs 4–20
are cumulative: each folder is a complete copy of the previous lab plus that
lesson's work, with its own README (what this lab adds, how to start it, how to
see it working).

| # | Lesson | What the lab produces |
|---|---|---|
| 1 | REST architecture and fundamentals | Guided exploration of a REST API with curl and Postman; a short worksheet classifying endpoints against REST constraints and maturity levels. Runs against a tiny local sample API included in the folder, not a public one. |
| 2 | HTTP protocol | A minimal HTTP server using only Python's standard library, to see raw requests, responses, methods, status codes, headers and content negotiation. |
| 3 | Resource modelling and contract design | A hand-written OpenAPI contract (`openapi.yaml`) for the Task Management API under `/api/v1`: resources, URLs, methods, status codes, error shape. This contract is the target for everything after it. |
| 4 | FastAPI application architecture | Project skeleton: app factory, routers, settings via pydantic-settings, health endpoint, tasks held in memory. |
| 5 | Request handling and async | Path, query, body and header parameters; status codes; dependency injection; `async def` versus `def`; in-memory task CRUD. |
| 6 | Validation and serialisation with Pydantic | Separate create / update / read schemas, field constraints, custom validators, response models. |
| 7 | PostgreSQL and SQLAlchemy | PostgreSQL in Docker Compose, engine and session setup, Task model, session dependency. |
| 8 | CRUD and transactions | Full task CRUD against the database, a thin data-access layer, commit / rollback behaviour, PUT versus PATCH. |
| 9 | Relational modelling and migrations | User model, user-to-task relationship, Alembic introduced, at least two migrations (initial, then a schema change). |
| 10 | Error handling | Custom exception types, global handlers, one consistent error format (RFC 9457 problem details), reshaped validation errors. |
| 11 | Authentication, OAuth 2.0 and JWT | Register, log in (OAuth2 password flow), short-lived access token, refresh token with rotation, log out, "who am I". |
| 12 | Authorisation | Tasks scoped to their owner, an admin role, a table mapping what was built to the OWASP API Security Top 10 (2023). |
| 13 | Pagination, filtering, sorting, rate limiting | Paginated task list with metadata, filters (status, due date, priority), whitelisted sorting, rate limiting on login and on the API. |
| 14 | Background processing | Welcome e-mail on registration (dummy sender that writes to a log/outbox), and a task export that returns 202 and can be polled for status. |
| 15 | Automated testing with Pytest | Test suite: fixtures, isolated test database, authenticated-client helpers, coverage of every endpoint, a coverage threshold. |
| 16 | Documentation and OpenAPI | Tags, summaries, examples, documented error responses and security scheme; exported `openapi.json`; comparison against the lab 3 contract; Postman collection generated from it. |
| 17 | External API integration and API management | Outbound call to an external service with timeouts, retries and failure handling, mocked in tests; CORS; versioning and deprecation policy. |
| 18 | Docker, CI/CD, cloud deployment | Multi-stage Dockerfile, Compose for the whole stack, GitHub Actions pipeline (lint, test, build image, publish image), deployment configuration for the chosen host. |
| 19 | Performance, caching, observability | Redis caching of task reads with invalidation, rate limiter moved to Redis, structured logs with request IDs, metrics endpoint, liveness and readiness probes, a small load test. |
| 20 | Complete and validate | End-to-end validation: full Postman collection run headlessly, contract check against lab 3, security checklist, final README. |

**Video length and starter files.** The owner set each video at 25–35 minutes:
roughly 8–10 minutes of concepts, 15–20 of live lab, 2 of recap. A lab's live
typing must fit that slot. Where it cannot, the lab folder gets a `starter/`
subfolder holding only the pre-written boilerplate files (not a second full
copy). Before recording, the instructor copies those files on top of the
previous lab's folder and types only the parts that teach the lesson. The
builder decides which labs need one by rehearsing the typing; expected
candidates are labs 9, 11, 13, 15, 18 and 19. The run-sheet names every starter
file and says in one line what is in it, so the instructor can tell students
what was prepared. The checks also confirm that "previous lab plus starter
files" still starts.

Dummy data: a seed command (from lab 9 on) creates a few fake users and tasks.
Every lab ships a `.env.example` with obviously fake values; no real secret is
ever committed.

### 5.3 Automated checks

Students do not write tests until lesson 15, so lab folders 1–14 contain no
test suite of their own. The repository still has to prove they work. A
top-level `checks/` folder therefore holds one check per lab that starts that
lab and exercises what that lab added. From lab 15 onward the lab's own test
suite runs as well. A GitHub Actions workflow runs every check on every push,
and its badge sits on the front page.

Lab 18's own pipeline (designer's call): GitHub only runs workflows from a
repository's root, so the student pipeline inside
`labs/lab-18-.../.github/workflows/` never runs here. It is kept there exactly
as a student would have it. On camera the instructor copies the lab folder into
a throwaway demo repository where it is the root, pushes, and shows the pipeline
running and publishing the image to GitHub's container registry from that demo
repository. This repository's root workflow builds the image to prove the
Dockerfile works but publishes nothing.

### 5.4 Instructor run-sheets

One Markdown file per lesson, all with the same sections:

1. **Outcome**: what the student can do after this video, in one or two lines.
2. **Before recording**: which lab folder to start from, reset commands, what
   should be open on screen.
3. **Opening**: the hook, i.e. the problem this lesson solves, phrased the way it
   would be said aloud.
4. **Concepts**: talking points as short prompts with the key phrases and
   analogies, not full sentences to read.
5. **Lab walkthrough**: numbered steps. Each has what to type or run, what to say
   while doing it, and the checkpoint the student should see.
6. **Break it on purpose**: one or two deliberate mistakes to make on camera
   and recover from (for example, forgetting to commit a transaction), because
   that is where students learn most.
7. **Recap and next lesson**: three takeaways and a one-line teaser.
8. **Timing**: target minutes per section.

`instructor/recording-checklist.md` covers the general setup: font size,
terminal and editor layout, clean Docker state, notifications off.

### 5.5 Client-facing front page

`README.md` is written for the client, not for students. It contains: one
paragraph on what this is; a course map table (lesson, lab folder, run-sheet,
what gets built); the one command that starts the finished API with dummy data;
where to click to see the interactive API docs; the checks badge; and a short
note that the lab split is adjustable to the client's content.

`docs/client-walkthrough.md` is the owner's order of play for the first client
call: what to show, in what sequence, in about ten minutes.

## 6. Decisions made by the owner

- The repository is the full solution, not a single sample lesson.
- The client is the first audience.
- Contents: code plus instructor run-sheets; no student material.
- One folder per lab (approach A).
- Dummy data is acceptable.
- Each video is 25–35 minutes.
- Undecided points are presented as 2–3 variants.

## 7. Open choices: variants and recommended pick

None of these were decided by the owner. Each is the designer's call and is
built as the recommended pick unless the owner says otherwise. All are recorded
in `docs/decisions.md` so the client can see the reasoning and so a switch is
cheap if the client's content dictates otherwise.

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

## 8. Left to the builder

- Exact library versions: use current stable releases at build time, pin them,
  and check current documentation rather than relying on memory.
- Internal package structure of the app, as long as it stays readable to a
  student who knows Java or C but little Python.
- The exact fields of a task beyond the obvious (title, description, status,
  priority, due date, owner, timestamps).
- How fixes are carried forward through later lab folders (by hand or with a
  helper script).
- Build order (designer's call; the owner gave no deadline): labs are built
  forward, 1 to 20, each checked before the next starts, because each is a copy
  of the one before. The client-facing pieces come as early as that allows: the
  front page skeleton and course map first, and run-sheets for lessons 1, 4 and
  11 written as soon as their labs exist, so there is something polished to
  show if a client call comes before the build is finished.
- Load-testing tool for lesson 19.
- Cross-platform command style in run-sheets (show one form that works in
  PowerShell, bash and zsh wherever possible; call out differences where not).

## 9. What done looks like

- All 20 lab folders exist; labs 4–20 each start with one documented command.
- The checks workflow passes for every lab on GitHub.
- The finished API (lab 20) starts with one command, seeds dummy data, serves
  interactive docs, and passes its own test suite and the headless Postman run.
- All 20 run-sheets exist in the common format.
- The front page lets someone who has never seen the repository find any lesson's
  code and run-sheet in two clicks.
- The repository is on GitHub, private, with no real secrets in its history.
