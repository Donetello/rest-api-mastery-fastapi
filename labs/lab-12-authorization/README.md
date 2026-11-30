# Lab 12: authorization and access control

Lab 11 answered "who are you?". It left the other question open: any signed-in user could
read, change and delete anyone's tasks, and a new task still took `owner_id` from the request
body. This lab closes both holes and adds an administrator role.

Docker Desktop (or Docker Engine with the Compose plugin) must be running.

## What it adds

| File | Purpose |
|---|---|
| `app/repositories/tasks.py` | `TaskRepository(session, owner_id)`: the owner is in every SELECT and DELETE, is set on create, and a write to a task that is not the owner's is refused. A task that belongs to someone else is not found |
| `app/api/v1/deps.py` | `get_task_repository` builds the repository from `CurrentUser`; `require_admin` and `AdminUser` (403 unless the user's role is `admin`) |
| `app/api/v1/admin.py` | `GET /api/v1/admin/users`: every user, admins only |
| `app/api/v1/tasks.py`, `app/schemas/task.py` | `owner_id` is gone from `TaskCreate` and `TaskReplace`; sending it is a 422. `TaskRead` still shows it |
| `app/api/v1/users.py` | `GET /users/{user_id}/tasks` is removed; `GET /users/me` stays |
| `app/models/user.py`, `app/schemas/user.py` | `users.role` (`user` or `admin`, default `user`); `UserRead` shows it, `UserCreate` does not have it |
| `migrations/versions/0004_user_role.py` | adds `users.role` with a server default, so it works on a database that already has users |
| `app/services/auth.py` | the access token's `role` claim is the user's real role |
| `app/seed.py` | `admin@example.com` is an admin; running it again also promotes the admin in a database made by lab 11 (it never demotes anyone) |
| `owasp-api-top10.md` | one row per OWASP API Security Top 10 (2023) item: where it could hit this API, what we built, which lab. A document to read through, not code |

## How it works

- **Ownership lives in the data layer, not in an `if` per route.** `get_task_repository` reads the signed-in user and builds `TaskRepository(session, user.id)`. Every query that repository runs carries `owner_id`, so no route can forget it.
- **404, not 403, for another user's task.** A task that exists but is not yours gets the same 404 problem as a task that does not exist (the contract's decision, lab 3): a 403 would tell an attacker which ids are in use. This covers `GET`, `PUT`, `PATCH` and `DELETE`, and the list simply does not contain other users' tasks.
- **The client never names the owner.** `owner_id` is not an input field; the schemas use `extra="forbid"`, so a body that contains it is a 422 instead of being quietly ignored. A task is created for the caller, and `PUT` can no longer move a task to someone else.
- **`role` is never accepted from a request body.** `UserCreate` has no `role` field, so `"role": "admin"` at registration is a 422. There is no API that promotes a user, on purpose: the seed (`python -m app.seed`) or SQL is the only way. For example, with the database from `docker compose`: `docker compose exec db psql -U taskapi -d taskapi -c "UPDATE users SET role = 'admin' WHERE email = 'carol@example.com'"`.
- **403 is for functions, 404 for objects.** `GET /admin/users` answers 401 without a token and 403 to a signed-in user who is not an admin: the caller already knows the route exists, and the question is a permission.
- **The token's `role` claim is information only.** `require_admin` decides from the user row that `get_current_user` loads, so a demoted admin loses access at once, even while a token that still says `admin` is valid.
- **Admins get no special access to other users' tasks.** Task routes are scoped to the caller whatever the role.

## Start it

From this folder, copy the settings file (PowerShell: `Copy-Item .env.example .env`;
bash or zsh: `cp .env.example .env`). Then start the database and wait until it is healthy:

```
docker compose up -d --wait db
```

create the tables, fill in the demo data:

```
uv run alembic upgrade head
uv run python -m app.seed
```

then start the API:

```
uv run uvicorn app.main:app --reload
```

Coming from lab 11 with data you want to keep: copy this folder over your lab 11 folder, run
`uv run alembic upgrade head` (every existing user becomes a `user`), then `uv run python -m app.seed`
(`admin@example.com` becomes an admin).

Without uv, use a virtual environment and pip instead (once):

```
python -m venv .venv
```

Activate it (PowerShell: `.venv\Scripts\Activate.ps1`; bash or zsh: `source .venv/bin/activate`), then:

```
pip install -r requirements.txt
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload
```

If port 5432 is already used on your machine, put `DB_PORT=5433` in `.env` before starting;
both `docker compose` and the API read it.

## See it working

Open <http://127.0.0.1:8000/docs>. The seed users all have the password `Password123!`.

- Click **Authorize** as `bob@example.com`. `GET /api/v1/tasks` lists only Bob's tasks. `GET /api/v1/tasks/1` (Alice's) is a 404 problem, exactly like `GET /api/v1/tasks/9999`. `DELETE /api/v1/tasks/1` is the same 404, and Alice still has the task.
- `POST /api/v1/tasks` with `{"title": "Mine"}`: 201, and `owner_id` is Bob's id. With `{"title": "Mine", "owner_id": 1}`: 422 naming `owner_id`.
- `GET /api/v1/users/2/tasks` is gone (404).
- `GET /api/v1/admin/users` as Bob: 403 problem. Log out: 401. Authorize as `admin@example.com`: 200 with all three users and their `role`.
- `POST /api/v1/auth/register` with `{"email": "mallory@example.com", "password": "Password123!", "full_name": "Mallory", "role": "admin"}`: 422 naming `role`.
- Decode an admin's access token (`uv run python -c "import jwt, sys; print(jwt.decode(sys.argv[1], options={'verify_signature': False}))" <token>`): `'role': 'admin'`.

With curl (`curl.exe` in PowerShell): log in with `curl -X POST http://127.0.0.1:8000/api/v1/auth/login -d "username=bob@example.com&password=Password123!"`, then `curl -i http://127.0.0.1:8000/api/v1/tasks/1 -H "Authorization: Bearer <access_token>"`.

To run the check, from the repository root (it starts its own database on a free port and removes everything afterwards):

```
uv run --project checks pytest checks/test_lab_12.py -v
```

## Reset

Stop the server with Ctrl+C. To stop the database and keep the data: `docker compose down`.
To stop it and delete all stored data, then build the tables and the demo data again:

```
docker compose down -v
docker compose up -d --wait db
uv run alembic upgrade head
uv run python -m app.seed
```

## Reading material: OWASP

`owasp-api-top10.md` lists the OWASP API Security Top 10 (2023) and says, item by item, what this API
does about it and which lab deals with what is still open. Lab 12 closes API1 (object level
authorization), API3 (object property level authorization) and API5 (function level authorization).

## starter/

`starter/owasp-api-top10.md` is a copy of the table above. It is a document the instructor walks
through in lesson 12, not code, so it is not typed live; the lesson copies it in.
