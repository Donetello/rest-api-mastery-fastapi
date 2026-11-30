# Security checklist: OWASP API Security Top 10 (2023) and this API

Lab 12 wrote this table when several rows were only partly closed. Every row is now closed, and every row points at the code that closes it and at a test that fails if the code goes. Source of the risks: the OWASP API Security Top 10, 2023 edition (<https://owasp.org/API-Security/>), names as OWASP prints them. Status is `Done` or `Not applicable`; a row that names no file, or a test that does not exist, fails `tests/test_security_checklist.py`.

| Risk | Status | Code | Test | How it is closed |
|---|---|---|---|---|
| API1:2023 Broken Object Level Authorization | Done | `app/repositories/tasks.py`, `app/api/v1/deps.py` | `tests/test_authorization.py::test_user_cannot_read_another_users_task`, `tests/test_authorization.py::test_user_cannot_change_or_delete_another_users_task` | `TaskRepository(session, owner_id)` puts the owner in every SELECT, UPDATE and DELETE, and `refuse_foreign` refuses a write to a task loaded for someone else: another user's task is a 404, the answer for a task that does not exist |
| API2:2023 Broken Authentication | Done | `app/services/auth.py`, `app/core/security.py`, `app/api/v1/auth.py` | `tests/test_auth.py::test_login_failure_looks_the_same_either_way`, `tests/test_auth.py::test_reusing_a_refresh_token_signs_every_session_out`, `tests/unit/test_security.py::test_a_token_signed_with_another_key_is_refused` | Argon2id hashes, one answer for an unknown e-mail and a wrong password, a fixed algorithm, 15-minute access tokens, rotating refresh tokens stored only as hashes, reuse of a used one signs everybody out |
| API3:2023 Broken Object Property Level Authorization | Done | `app/schemas/task.py`, `app/schemas/user.py` | `tests/test_authorization.py::test_the_owner_id_in_a_body_is_refused_not_obeyed`, `tests/test_security_claims.py::test_no_response_schema_has_a_password_or_a_hash_in_it` | `extra="forbid"` turns an unknown field (`owner_id`, `role`) into a 422; responses are built from schemas that have no password or hash field |
| API4:2023 Unrestricted Resource Consumption | Done | `app/core/rate_limit.py`, `app/schemas/common.py` | `tests/test_tasks_query.py::test_bad_query_parameters_are_422`, `tests/test_tasks_crud.py::test_tasks_are_rate_limited_per_user`, `tests/unit/test_redis_store.py::test_concurrent_hits_are_all_counted` | A page is at most 100 tasks, text fields and ids have bounds, 100 requests a minute per user, counted in Redis so every process and every restart shares the count. It does not cover a quota on how many tasks a user may own (see Known limits) |
| API5:2023 Broken Function Level Authorization | Done | `app/api/v1/admin.py`, `app/api/v1/deps.py` | `tests/test_authorization.py::test_admin_routes_refuse_a_normal_user`, `tests/test_authorization.py::test_a_role_in_the_token_does_not_make_an_admin` | `require_admin` reads the role from the user's row on every request: 403 for a user, 401 without a token, and no endpoint promotes anybody |
| API6:2023 Unrestricted Access to Sensitive Business Flows | Done | `app/core/rate_limit.py`, `app/api/v1/auth.py` | `tests/test_auth.py::test_sixth_login_attempt_in_a_window_is_429`, `tests/test_rate_limit_store_down.py::test_the_login_limiter_fails_closed` | Every sign-in attempt is counted per connection address (the server runs with `--no-proxy-headers`), then 429 with `Retry-After`; if the counter is unreachable the login is refused, never unlimited. It covers sign-in only: registration is not throttled, and the count is per address, not per account (see Known limits) |

## Known limits

These are choices, not open risks: each is true of the finished API and belongs to whoever runs it.

- No TLS in the container. The API listens on plain HTTP; a proxy or the hosting platform terminates HTTPS (`deploy/README.md`).
- `/docs`, `/redoc` and `/openapi.json` are served in every environment: the contract is public on purpose.
- `GET /metrics` has no authentication; publish it only to the monitoring network (`README.md`, `deploy/README.md`).
- `POST /auth/register` is not rate limited and a user may own any number of tasks; put a quota or a web application firewall in front if the service is public.
- The login limit counts per connection address, not per account.
- `GET /admin/users` is not paginated: it returns every user.
- Exports have no quota and no clean-up: a user may ask for as many as they like, and the files stay in `exports/` until someone removes them.
- Reuse detection and logout revoke refresh tokens only. An access token that was already issued keeps working until it expires (up to 15 minutes).
- Migrations run when the container starts, so two replicas starting at the same moment race to apply them; run `alembic upgrade head` as one step before starting replicas.
