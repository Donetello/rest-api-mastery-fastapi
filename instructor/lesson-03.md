# Lesson 03: Contract design

## Outcome

The student can design a REST API on paper: name resources, pick methods and status codes, define request and response schemas, and write it all down as an OpenAPI 3.1 contract that the rest of the course builds against.

## Before recording

- Start folder: an empty folder (the contract is written from nothing on camera). The reference end state is `labs/lab-03-contract-design`; keep its `openapi.yaml` open in a second window. No starter files.
- The contract is written live in outline and then completed from the prepared file. Typed by hand (158 non-blank lines): `openapi: 3.1.0`, the `info`, `servers` and `security` block, the `TaskRead` schema, `GET /tasks`, `POST /tasks` and `GET /tasks/{task_id}`, the `Problem` schema and one reusable error response (`Unauthorized`). Pasted from the finished `openapi.yaml`, one line of commentary each: the `# [paste: ...]` sections `tags`, `task-put-patch-delete`, `auth`, `users`, `exports`, `admin`, `health`, `security-scheme`, `list-query-parameters`, `task-path-parameter`, `export-path-parameter`, `other-problem-responses`, `other-task-schemas`, `user-and-token-schemas`, `export-and-health-schemas`. The `# [typed: ...]` and `# [paste: ...]` marker comments in the reference file show exactly where each part starts.
- Reset: delete the file you typed and start again. Nothing runs, so nothing else to clean up.
- On screen: editor with `openapi.yaml`, an OpenAPI preview beside it (a VS Code OpenAPI or Swagger preview extension; fallback: paste into <https://editor.swagger.io>), one terminal at the end for `python serve.py` and the check.
- Rehearse the lab once on Windows.

## Opening

- "The most expensive API bugs are decided before anyone writes code."
- A wrong URL, a vague status code, a field that should have been optional: cheap to fix in a text file today, painful once clients exist.
- Today: design the whole Task API as a contract. Every lab from here on is checked against it.

## Concepts

- Contract first: design, agree, then build. Keyword: architect's drawing.
- Nouns for resources, verbs for methods; plural collections, id in the path, filters in the query. Keyword: `/tasks`, never `/getTasks`.
- Paging with `limit` and `offset`, a `total`, `limit` capped at 100, a default sort. Keyword: cursor paging is the scale-up path.
- PUT replaces, PATCH changes some fields. Keyword: idempotent.
- Status codes are design: 201 plus `Location`, 204, 202 for exports (POST, poll, download), 401, 403, 404, 409, 422, 429, 503. Keyword: one meaning each.
- Someone else's task is a 404, not a 403. Keyword: do not leak existence.
- Integer ids are simple but never trusted alone. Keyword: filter by owner.
- URL versioning: `/api/v1`; breaking changes get a new version. Keyword: `/api/v1`.
- Errors in one shape: `application/problem+json`, an `errors` array for 422. Keyword: RFC 9457.
- OpenAPI 3.1: `paths`, `parameters`, `requestBody`, `responses`, `components`, `$ref`. Keyword: write once, reuse everywhere.

## Lab walkthrough

Say up front: "I will type the heart of this contract and paste the rest from a finished file, so we do not spend 30 minutes on YAML indentation." Typed live: 158 non-blank lines (counted in the reference `openapi.yaml`: the non-blank, non-comment lines in the `# [typed: ...]` parts, plus `openapi: 3.1.0` and the four structural keys `paths:`, `components:`, `responses:`, `schemas:`). Everything else is pasted. Type in this order; each step ends in the preview pane. Tip: type `get` on `/tasks` first, then copy it for the `get` on `/tasks/{task_id}`.

1. Info and servers.
   - **Type:** create `openapi.yaml`. Type `openapi: 3.1.0`, the `info` block (`title`, `version`, a short `description`), `servers` with one entry `- url: /api/v1`, and a top-level `security` entry `- OAuth2PasswordBearer: []`. Paste `tags` ("six groups for the documentation"). Add `paths:` below.
   - **Say:** "paths are relative to the server URL."
   - **See:** the preview shows "Task Management API 1.0.0" and the server `/api/v1`; an error about the empty `paths` and the unknown security scheme is expected for now.
2. The `TaskRead` schema.
   - **Type:** under `components:` then `schemas:` type `TaskRead` with all ten fields (`id`, `title` 1 to 200, `description` at most 2000 or `null`, `status` and `priority` as inline enums with defaults `todo` and `medium`, `due_date`, `completed_at`, `owner_id`, `created_at`, `updated_at`).
   - **Say:** "a type list says nullable."
   - **See:** the preview's Schemas section shows `TaskRead` with its enum values.
3. The Problem schema and one error response.
   - **Type:** `Problem` (`type`, `title`, `status`, `detail`, `instance`, optional `errors` array of `{field, message}`). Under `components.responses` type `Unauthorized` (with a `WWW-Authenticate` header) with only `application/problem+json` content that `$ref`s `Problem`. Paste `other-problem-responses` ("not found, validation failed, forbidden, conflict, too many requests, not ready: same shape, different words").
   - **Say:** "one error shape, one client handler."
   - **See:** `Problem` appears in Schemas and the responses list shows seven reusable responses.
4. `GET /tasks`.
   - **Type:** under `paths:` type `/tasks` with `get` (`listTasks`: seven `$ref` parameters, then responses `200` `TaskPage`, `401`, `422`, `429`). The parameters and `TaskPage` do not exist yet: leave the `$ref`s unresolved and say so. Paste `list-query-parameters` (it brings its own `parameters:` key; "limit 1 to 100 default 20, offset, the filters, and the sort rule") and `other-task-schemas` under `components.schemas` ("status and priority enums, create, update, replace and the page envelope").
   - **Say:** "unresolved for now, resolved by the paste."
   - **See:** the preview shows `GET /tasks` with seven query parameters and a `TaskPage` response.
5. `POST /tasks`.
   - **Type:** `post` (`createTask`: request body `TaskCreate`; `201` with a `Location` header and `TaskRead`; `401`; `422`).
   - **Say:** "created means 201 and a Location."
   - **See:** the preview shows `POST /tasks` with `201`, a `Location` header and a body schema with `title` required.
6. `GET /tasks/{task_id}`.
   - **Type:** the path with the shared `parameters` entry (`$ref` to `TaskId`) and `get` (200 `TaskRead`, 401, 404). Paste `task-path-parameter` (into that `parameters:` block; "integer, at least 1").
   - **Say:** "no 403 here: someone else's task is a 404."
   - **See:** the `404` reads "No such resource, or it belongs to someone else."
7. The remaining operations.
   - **Type:** paste, one line of commentary each, from the finished file:
     - `task-put-patch-delete`: "replace sends everything, patch sends what changed, delete answers 204 with no body."
     - `auth`: "register, login with a form because OAuth2 says so, refresh, logout; these four need no token."
     - `users`: "`/users/me`, the signed-in user."
     - `exports`: "create returns 202 and a Location, then poll, then download the CSV."
     - `admin`: "the only place a 403 appears."
     - `health`: "liveness and readiness; readiness can answer 503."
   - **Say:** "seventeen operations, one line each."
   - **See:** the preview shows 17 operations grouped under Health, Auth, Users, Tasks, Exports and Admin; references to the last components remain unresolved.
8. The remaining components.
   - **Type:** paste, one line each: `security-scheme` (it brings its own `securitySchemes:` key; "password flow, token URL `/api/v1/auth/login`"), `export-path-parameter`, `user-and-token-schemas` ("user, create-user with its limits, token pair, refresh request") and `export-and-health-schemas` ("export status moves pending, running, done or failed").
   - **Say:** "now every reference resolves."
   - **See:** the preview shows no errors, and the Authorize button appears.
9. Check it.
   - **Type:** from the repository root `uv run --project checks pytest checks/test_lab_03.py -v`. Then in the lab folder `python serve.py` and open `http://127.0.0.1:8000/openapi.yaml`.
   - **Say:** "from lab 4 on, the code matches this file."
   - **See:** all tests pass, including "declares exactly the agreed operations"; the YAML shows in the browser.

## Break it on purpose

- Do this before step 4, as a cut-in (it needs nothing typed so far): in a scratch file type the first draft the way many teams start: `/getTasks`, `/createTask`, `/deleteTask?id=42`, all `POST`, all answering `200` with `{"success": false}` on errors. Ask the audience: what is wrong? Then refactor it on camera: nouns not verbs, the right method per action, ids in the path, real status codes. Say: "same API, but now a client can guess the next URL." Checkpoint: the scratch file ends up with `GET /tasks`, `POST /tasks`, `DELETE /tasks/{task_id}`.
- Debate 403 versus 404 for someone else's task. Put the question to the audience: Alice asks for Bob's task 42; which status? Argue 403 first ("it is honest"), then show the leak: an attacker can walk ids 1 to 1000 and map which exist. Land on 404 and record the reasoning in `design-notes.md`. Mention the cost (a less specific message) and the rule for 403: a permission on an action the caller already knows about, such as `/admin/users`.

## Recap and next lesson

- Resources are nouns, methods are verbs, status codes are part of the design.
- The contract (`openapi.yaml`) is written first and every later lab is checked against it.
- Decide hard questions early and write down why: 404 not 403, integer ids, limit/offset, `/api/v1`, exports that answer 202.
- Next: lab 4, the first real FastAPI app, with the project layout that implements this contract.

## Timing

- Opening: 2 min
- Concepts: 9 min
- Lab walkthrough: 15 min
- Break it on purpose: 4 min
- Recap and next lesson: 2 min
