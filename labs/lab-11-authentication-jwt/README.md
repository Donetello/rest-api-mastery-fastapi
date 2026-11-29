# Lab 11: authentication with OAuth 2.0 and JWT

Until lab 10 anyone could create users and read or change every task. This lab adds
accounts with passwords, a login that follows the OAuth 2.0 password flow (so the
**Authorize** button in `/docs` works), short-lived JWT access tokens, long-lived refresh
tokens that rotate on every use, and logout. Every task route now needs a valid access token.

Docker Desktop (or Docker Engine with the Compose plugin) must be running.

## Deliberately not finished: any signed-in user can still reach any task

This lab answers "who are you?" (authentication), not "what may you do?" (authorization).
All `/tasks` routes and `GET /users/{user_id}/tasks` require a valid access token, but
they are **not scoped by owner**: once signed in, Alice can read, change and delete Bob's
tasks, and a new task still takes `owner_id` from the request body. That is intentional
for one more lesson: lesson 12 scopes every task to its owner and adds an admin role.

## What it adds

| File | Purpose |
|---|---|
| `app/core/security.py` | `hash_password` / `verify_password` (Argon2id through `pwdlib`), `create_access_token` / `decode_access_token` (HS256 JWT through `PyJWT`), `new_refresh_token` (a random opaque value and its SHA-256 hash) |
| `app/services/auth.py` | `AuthService`: login, refresh with rotation and reuse detection, logout |
| `app/api/v1/auth.py` | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout` |
| `app/api/v1/deps.py` | `get_current_user` and `CurrentUser`: reads `Authorization: Bearer <token>`, checks it, loads the user |
| `app/api/v1/users.py` | `GET /users/me`. Lab 9's temporary `POST /users` is gone: `/auth/register` replaces it |
| `app/api/v1/tasks.py` | every task route depends on `get_current_user` |
| `app/models/refresh_token.py`, `app/repositories/refresh_tokens.py`, `app/schemas/auth.py` | the `refresh_tokens` table, its SQL, and the `TokenPair` / `RefreshRequest` bodies |
| `app/models/user.py`, `app/schemas/user.py` | `users.hashed_password`; `UserCreate` gains `password` (8 to 128 characters). `UserRead` has no password field |
| `migrations/versions/0003_auth.py` | adds `users.hashed_password` and creates `refresh_tokens` (unique `token_hash`, index on `user_id`) |
| `app/config.py`, `.env.example` | `SECRET_KEY` (required, at least 32 characters), `ACCESS_TOKEN_MINUTES` (15), `ACCESS_TOKEN_SECONDS` (unset; overrides the minutes; must be above 0), `REFRESH_TOKEN_DAYS` (7) |
| `app/core/errors.py` | every 401 carries `WWW-Authenticate: Bearer` |
| `app/seed.py` | the three demo users get the password `Password123!` |

New dependencies: `pyjwt`, `pwdlib[argon2]` and `python-multipart` (FastAPI needs it to read the login form).

## How it works

- **Passwords** are stored only as Argon2id hashes (`$argon2id$...`). The hash is slow on purpose, so it runs in a worker thread (`asyncio.to_thread`) and the event loop keeps serving other requests.
- **Login** takes the OAuth2 password form: `username` (it carries the e-mail address) and `password`, as `application/x-www-form-urlencoded`. A wrong password and an unknown e-mail get the same 401 problem body. They also take the same time: for an unknown e-mail the server still checks the password against a fixed dummy hash, so the response time does not reveal which e-mails have an account. That protection covers login only: registration still answers 409 for an e-mail that is taken, by design (the contract says so, and a user needs to know).
- **Access token**: an HS256 JWT with `sub` (the user id), `role` (always `user` until lesson 12), `iat`, `exp` and `jti`, valid 15 minutes (`expires_in: 900`). It is signed, not encrypted: anyone can read it, nobody can change it without the key. It is never stored. The server decodes it with an explicit `algorithms=["HS256"]` list (so `alg: none` and other algorithms are refused) and requires `exp` and `sub`; `get_current_user` also refuses a `sub` that is not a positive id the `users.id` column can hold (401, never 500).
- **Refresh token**: a random opaque string (`secrets.token_urlsafe`), valid 7 days. Only its SHA-256 hash is stored, so a copy of the database contains no usable token.
- **Rotation**: a refresh token works once. `POST /auth/refresh` revokes it and returns a new pair; the old row points to its successor (`replaced_by_id`). Presenting a token that is already revoked means two parties hold it, so the server revokes every live refresh token of that user and answers 401: the thief and the real user both have to log in again. The row is locked while it is checked (`SELECT ... FOR UPDATE`), so two refreshes with the same token cannot both succeed. By design, that includes an honest client that sends the same refresh token twice (a double click, a retry after a timeout): the second request counts as a replay and signs the user out on every device.
- **The revocation survives its own 401.** Each request runs in one transaction that `get_session` commits when the route finishes and rolls back when it raises. The reuse branch therefore commits the revocation itself, then raises the 401; the rollback that follows has nothing left to undo.
- **Logout** revokes the refresh token and returns 204. Logging out with a token that is already revoked is still 204; an unknown token is 401. The access token stays valid until it expires (at most 15 minutes): that is the price of not storing access tokens.
- A token whose user was deleted is 401, and so is an expired refresh token.
- Without `SECRET_KEY`, or with one shorter than 32 characters, the app refuses to start with a settings error that names `secret_key` (and does not print the rejected value).

## Start it

This lab adds a column that existing users cannot fill, so start from an empty database:
if you ran lab 10 in this folder before, run `docker compose down -v` first.

From this folder, copy the settings file (PowerShell: `Copy-Item .env.example .env`;
bash or zsh: `cp .env.example .env`). Do it again even if you have a `.env` from an earlier
lab: this one needs `SECRET_KEY`. Then start the database and wait until it is healthy:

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

Open <http://127.0.0.1:8000/docs>.

- `GET /api/v1/tasks` without signing in: 401 problem, header `www-authenticate: Bearer`.
- Click **Authorize**, enter `alice@example.com` and `Password123!` (leave the client fields empty). Now `GET /api/v1/users/me` returns Alice and `GET /api/v1/tasks` lists the tasks.
- `POST /api/v1/auth/register` with `{"email": "carol@example.com", "password": "Password123!", "full_name": "Carol Cook"}`: 201, and the answer has no password field. The same again: 409. A 7-character password: 422 naming `password`.
- `POST /api/v1/auth/login` with a wrong password, then with an unknown e-mail: the same 401 body.
- Take the `refresh_token` from a login and send it to `POST /api/v1/auth/refresh` as `{"refresh_token": "..."}`: a new pair. Send the old one again: 401, and the new one stops working too.
- Read your token: it is three base64url parts joined by dots. `uv run python -c "import jwt, sys; print(jwt.decode(sys.argv[1], options={'verify_signature': False}))" <token>` prints its claims without any key.
- A 5-second token: add `ACCESS_TOKEN_SECONDS=5` to `.env` and restart the server (`--reload` does not watch `.env`). A login now says `expires_in: 5`, and `/users/me` with that token is 401 after five seconds. Remove the line and restart.

With curl (`curl.exe` in PowerShell): `curl -X POST http://127.0.0.1:8000/api/v1/auth/login -d "username=alice@example.com&password=Password123!"`, then `curl http://127.0.0.1:8000/api/v1/users/me -H "Authorization: Bearer <access_token>"`.

To run the check, from the repository root (it starts its own database on a free port and removes everything afterwards):

```
uv run --project checks pytest checks/test_lab_11.py -v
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

## starter/

Files the instructor copies in during lesson 11 instead of typing them; the finished
versions are in `app/` and `migrations/`. `starter/app/core/security.py`,
`starter/app/services/auth.py` and `starter/app/api/v1/auth.py` are partial: the lesson
types the rest into them.
