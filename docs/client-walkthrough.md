# Client walkthrough

An order of play of about ten minutes for a first look at this repository. Everything shown here runs on one machine with Docker
Desktop running and nothing else installed. Do the start command of part 2 before the call, because the first build downloads images.

| Part | What | Time |
|---|---|---|
| 1 | The front page and the course map | 1 min |
| 2 | Start the finished API, log in, create and complete a task | 3 min |
| 3 | A run-sheet: how a lesson runs on camera | 2 min |
| 4 | Lab 11 against lab 12: the progression, lesson by lesson | 1 min |
| 5 | The green Checks run | 1 min |
| 6 | The decisions, and how the split adapts to your content | 2 min |

## Part 1: The front page and the course map (1 min)

Open the [front page](../README.md) and scroll to the course map.

- Twenty rows: one lesson, one lab folder and one run-sheet each. Each lab is a complete, working copy that builds on the one before.
- Labs 1 to 3 are concepts (REST, HTTP, the API contract); lab 4 is the first FastAPI app; labs 5 to 20 grow it into the finished Task
  Management API.
- Say: the repository holds code, run-sheets and a record of the decisions made, with no slides or handouts; all data is dummy.

## Part 2: Start the finished API (3 min)

From the repository root, in PowerShell, bash or zsh:

```
cd labs/lab-20-complete-and-validate
docker compose up -d --build --wait
```

It returns when the API, PostgreSQL, Redis and the notification stand-in are healthy; the database is migrated and holds demo data
(see the [lab 20 README](../labs/lab-20-complete-and-validate/README.md)). Four ports are published on loopback: 8000 (`API_PORT`),
5432 (`DB_PORT`), 6379 (`REDIS_PORT`) and 8100 (`NOTIFY_PORT`). If one is taken, copy `.env.example` to `.env` in that folder and
change that variable first.

1. Open <http://127.0.0.1:8000/docs>: the interactive documentation, generated from the code and checked against the contract of lab 3.
2. Click **Authorize**, enter `alice@example.com` and `Password123!` (demo data) in `username` and `password`, and click Authorize.
3. `GET /api/v1/tasks`: Alice's five seeded tasks.
4. `POST /api/v1/tasks` with `{"title": "Show the client"}`: 201, with the new task and its id.
5. `PATCH /api/v1/tasks/{id}` with that id and `{"status": "done"}`: the task now has `status` `done` and a `completed_at`.
6. Say: Alice's token cannot see Bob's tasks (404), and every error is a standard `application/problem+json` document.

When finished, stop and delete everything with `docker compose down -v`. `python scripts/validate.py` in the same folder does
all of this without a click (stack, tests, contract, an end-to-end collection, ruff) and removes what it started; it needs
[uv](https://docs.astral.sh/uv/) as well.

## Part 3: How a lesson runs on camera (2 min)

Open the [lesson 11 run-sheet](../instructor/lesson-11.md) (authentication with OAuth 2.0 and JWT).

- **Opening** and **Concepts** are prompts and key phrases, never sentences to read aloud.
- **Lab walkthrough** is eleven numbered steps in typing order, nine of them typed (the first only starts the server, the last runs the check). Each has **Type** (the edit), **Say** (one phrase) and **See** (something
  visible), and the typed lines are counted against a 160-line budget; anything beyond goes into `starter/`.
- **Break it on purpose** is where students learn most: decode a token on camera, let a token expire, replay a refresh token and
  watch the whole session get revoked.
- **Timing** adds up to 25 to 35 minutes.

The general setup before every recording is in the [recording checklist](../instructor/recording-checklist.md).

## Part 4: Lab 11 against lab 12 (1 min)

Each folder is the previous one plus that lesson's work. Show the change in the editor, or list it from the repository root:

```
git diff --stat HEAD:labs/lab-11-authentication-jwt HEAD:labs/lab-12-authorization
```

Open [lab 11](../labs/lab-11-authentication-jwt) and [lab 12](../labs/lab-12-authorization) side by side: lab 12 scopes every task query to
its owner and adds the admin role. The [lab 12 run-sheet](../instructor/lesson-12.md) shows the typing order.

## Part 5: The green Checks run (1 min)

Open the badge at the top of the [front page](../README.md): the **Checks** workflow on GitHub Actions. One job covers the
repository-wide checks and there is one job for each of the 20 labs, each starting its lab as the README says and exercising it
(lab 20 starts the whole stack). All of them are green.

## Part 6: Decisions and the split (2 min)

Open [docs/decisions.md](decisions.md).

- The 15 choices that were not fixed in advance, each with its variants, the pick, and what happened during the build. The one
  most likely to change is the cloud host (Render); the image and pipeline are host-neutral.
- Below the table, "What changed during the build": the few things that moved while building, and why.
- Say: the split into 20 lessons adapts to your content. Labs can be merged, split or reordered, and because each folder is a
  complete copy, a change stays local to the lessons it touches.
