# Contract changelog

## 1.1.0, wording only (lab 19)

`GET /health/ready` was built, so `pending.txt` is empty now. Its summary and the `NotReady` description say that readiness checks the database and Redis, and that the problem document names the one that failed. No operation, status, parameter or schema property changed.

## 1.1.0

Starts from the lesson 3 contract (1.0.0). Only response entries were added; no operation, parameter or schema property changed.

Why: lesson 16 compared the contract with what the API really answers. Rate limiting was designed in lesson 13, after the contract was written, and validation errors on path ids, forms and bodies were under-specified. A contract that omits a status the API returns is wrong too, so it is versioned instead of ignored.

Added `429 TooManyRequests` (the rate limiter is a dependency of the whole `/tasks` and `/tasks/exports` routers):

- `POST /tasks`
- `PUT /tasks/{task_id}`
- `PATCH /tasks/{task_id}`
- `GET /tasks/{task_id}`
- `DELETE /tasks/{task_id}`
- `POST /tasks/exports`
- `GET /tasks/exports/{export_id}`
- `GET /tasks/exports/{export_id}/download`

Added `422 ValidationFailed` (a path id outside 1 to 2147483647, or a malformed form or body):

- `GET /tasks/{task_id}`
- `DELETE /tasks/{task_id}`
- `GET /tasks/exports/{export_id}`
- `GET /tasks/exports/{export_id}/download`
- `POST /auth/login`
- `POST /auth/refresh`
- `POST /auth/logout`

## 1.0.0

The contract written by hand in lesson 3.
