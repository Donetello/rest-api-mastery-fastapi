# Design notes

Why the contract in `openapi.yaml` looks the way it does. Every later lab is built
and checked against it, so a change here is a change to the whole course.

## Resource naming

URLs name things, methods say what to do with them. So `GET /tasks`, not
`/getTasks`, and `DELETE /tasks/{task_id}`, not `/deleteTask?id=`.

- Plural nouns for collections: `/tasks`, `/users`. One rule means nobody has to guess
  whether it is `/task/5` or `/tasks/5`.
- The id is part of the path because it identifies the resource. Filters, sorting and
  paging go in the query string because they only shape a view of a collection.
- The current user is `/users/me`: it avoids sending your own id, and it cannot be
  used to ask about someone else.
- Actions that are not a good fit for CRUD still get a noun: logging in creates a
  token pair, so it is `POST /auth/login`, not `/loginUser`.

## PUT versus PATCH

- `PUT /tasks/{task_id}` replaces the whole task. The body is `TaskReplace`, the same
  fields as creating one. A field left out goes back to its default, so repeating the
  same PUT always gives the same result (it is idempotent).
- `PATCH /tasks/{task_id}` changes only the fields you send (`TaskUpdate`, every field
  optional). It is what a "mark as done" button needs: send `{"status": "done"}`, do not
  re-send the title and risk overwriting an edit someone else just made.
- Both exist because they answer different questions. Clients that hold the full object
  use PUT; clients that change one field use PATCH.

## 404, not 403, for another user's task

If Alice asks for Bob's task 42, the answer is `404 Not Found`, the same answer she gets
for task 9999 that does not exist.

- A `403` says "it exists, but not for you". That leaks information: an attacker can walk
  the ids and learn which ones are in use, and whose.
- With `404` the two cases look identical, so nothing leaks.
- The same rule covers `PUT`, `PATCH`, `DELETE` and the export endpoints.
- `403` is kept for cases where the caller already knows the thing exists and the
  question is a permission on the action: `GET /admin/users` for a normal user.
- Cost: a client that really is mistaken about ownership gets a less specific message.
  We accept that; the `detail` text can still say "task not found".

## Integer ids

Ids are plain integers, from the database sequence.

- Short, readable in URLs and logs, easy to type in a test or a curl command.
- The database indexes them cheaply, and `task_id: integer` is easy to validate.
- Because ids can be guessed, they are never trusted on their own: every task lookup also
  filters on the owner (see the 404 rule above).
- Alternative: UUIDs, which cannot be guessed and can be created on the client. We trade
  that away for readability in a course; switching is a type change in this file.

## limit/offset paging

`GET /tasks?limit=20&offset=40` returns `{items, total, limit, offset}`.

- Easy to explain, easy to implement (`LIMIT` and `OFFSET` in SQL), and the client can
  jump to any page because `total` is in the response.
- `limit` is capped at 100 so one request cannot ask for the whole table; the default is 20.
- The default sort is `-created_at`. Paging without a stable sort order is meaningless, so
  there is always one.
- Weakness: deep offsets get slow, and rows added while paging can shift pages. Cursor
  (keyset) paging fixes both and is the scale-up path; it is explained in lesson 13 but not built.

## URL versioning

The server URL is `/api/v1`, and paths in the contract are relative to it.

- Visible: you can see the version in a browser, a log line or a curl command.
- Easy to route and to run `v1` and `v2` side by side during a migration.
- A new version is for breaking changes only. Adding an optional field or a new endpoint
  is not breaking, so it stays in `v1`.
- Alternatives (a header or media-type version) keep URLs "pure" but are harder to try by hand.

## Exports are a sub-resource and answer 202

`POST /tasks/exports` creates an export; `GET /tasks/exports/{export_id}` shows how it is doing;
`GET /tasks/exports/{export_id}/download` returns the CSV.

- A big export can take longer than a request should wait. So the server does not do
  the work inside the request; it records the job and answers `202 Accepted`, meaning
  "I took it, it is not done".
- The `Location` header and `download_url` tell the client where to look. The client polls
  until `status` is `done` (it moves `pending`, `running`, `done` or `failed`).
- It is a resource, not a verb (`/tasks/export`, `/exportTasks`), because the job has an
  id, a status and a life of its own: you can ask about it later, after a restart.
- It lives under `/tasks` because it exports tasks, and the owner rule still applies.
  Another user's export is a `404`.
- Downloading before it is finished is a `409 Conflict`: the request is fine, the export's
  current state is not.
- Routing note: `/tasks/exports` must be registered before `/tasks/{task_id}` in lab 4 onward,
  so the word "exports" is not read as a task id (it would be a 422, since ids are integers).

## Errors

Every 4xx and 5xx is `application/problem+json` (RFC 9457) with the `Problem` schema.
Validation failures (`422`) add an `errors` array of `{field, message}`, so a form can
mark the right input. One error shape means one piece of client code.
