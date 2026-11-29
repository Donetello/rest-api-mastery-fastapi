# Lesson 03: Contract design

## Outcome

The student can design a REST API on paper: name resources, pick methods and status codes, define request and response schemas, and write it all down as an OpenAPI 3.1 contract that the rest of the course builds against.

## Before recording

- Start folder: an empty folder (the contract is written from nothing on camera). The reference end state is `labs/lab-03-contract-design`; keep its `openapi.yaml` open in a second window. No starter files.
- The contract is written live in outline and then completed from the prepared file. Typed by hand: the `info` and `servers` block, the `Task` schemas, the `/tasks` and `/tasks/{task_id}` paths, the `Problem` schema and its three common responses. Pasted from the finished `openapi.yaml`, one line of commentary each: `# [paste: ...]` sections `list-query-parameters`, `task-path-parameter`, `auth`, `users`, `exports`, `admin`, `health`, `security-scheme`, `export-path-parameter`, `other-problem-responses`, `user-and-token-schemas`, `export-and-health-schemas`. The `# [typed: ...]` and `# [paste: ...]` marker comments in the reference file show exactly where each part starts.
- Reset: delete the file you typed and start again. Nothing runs, so nothing else to clean up.
- On screen: editor with `openapi.yaml`, an OpenAPI preview beside it (a VS Code OpenAPI or Swagger preview extension; fallback: paste into <https://editor.swagger.io>), one terminal at the end for `python serve.py` and the check.
- Rehearse the lab once on Windows.

## Opening

- "The most expensive API bugs are decided before anyone writes code."
- A wrong URL, a vague status code, a field that should have been optional: cheap to fix in a text file today, painful once clients exist.
- Today: design the whole Task API as a contract. Every lab from here on is checked against it.

## Concepts

- Contract first: design, agree, then build. Analogy: architect's drawing before the builders.
- Resources are nouns, methods are verbs: `GET /tasks`, never `/getTasks`; `DELETE /tasks/42`, never `/deleteTask?id=42`.
- Plural collections, id in the path, filters and paging in the query string. `/users/me` for "myself".
- PUT replaces, PATCH changes some fields; PUT is idempotent.
- Status codes as part of the design: 201 plus `Location` on create, 204 on delete, 202 for work that is not done yet, 401 who are you, 403 not allowed, 404 not found, 409 clash, 422 broken rules, 429 slow down, 503 not ready.
- 404, not 403, for another user's task: do not reveal that it exists.
- Integer ids: readable and simple; never trust them alone, always filter by owner.
- limit/offset paging with a `total`; cap `limit` at 100; always a default sort. Cursor paging is the scale-up path (name it, do not build it).
- URL versioning: `/api/v1`. Breaking changes only get a new version.
- Exports as a sub-resource: POST creates a job, 202, poll the resource, download when done.
- Errors: one shape, RFC 9457 `application/problem+json`, with an `errors` array for 422.
- OpenAPI 3.1 vocabulary: `paths`, `operations`, `parameters`, `requestBody`, `responses`, `components` and `$ref`. Java analogy: an interface file plus DTO classes. Why `$ref`: write once, reuse everywhere.
- Preview of what pays off later: FastAPI will generate this same document from code, and the checks compare against it.

## Lab walkthrough

Say up front: "I will type the outline of this contract and paste the rest from a finished file, so we do not spend 30 minutes on YAML indentation." Type in this order; each step ends in the preview pane. Tip: type the first operation, then copy and edit it for the next (PUT and PATCH are close cousins). About 280 lines are typed in total; keep the pace brisk and say what each block is for rather than reading it.

1. Info and servers. Create `openapi.yaml`. Type: `openapi: 3.1.0`, the `info` block (`title`, `version`, a short `description`), `servers` with one entry `- url: /api/v1`, the six `tags`, and a top-level `security` entry `- OAuth2PasswordBearer: []`. Add `paths:` below. Say: "paths are written relative to the server URL, so `/tasks` really is `/api/v1/tasks`." Checkpoint: the preview shows "Task Management API 1.0.0" and the server `/api/v1`. An error about the empty `paths` and the unknown security scheme is expected for now.
2. Task schemas. Under `components:` then `schemas:` type `TaskStatus` and `TaskPriority` (enums), then `TaskRead` with all ten fields (`id`, `title` 1 to 200, `description` at most 2000 or `null`, `status` default `todo`, `priority` default `medium`, `due_date`, `completed_at`, `owner_id`, `created_at`, `updated_at`). Say: "type `[string, "null"]` is how 3.1 says nullable." Then `TaskCreate` (only `title` required; define the property list with the anchor `&task_fields`), `TaskUpdate` (`properties: *task_fields`, nothing required) and `TaskReplace` (same anchor, `title` required). Then `TaskPage` (`items`, `total`, `limit`, `offset`). Say: "Create needs a title; Update needs nothing; Replace needs everything that is required." Checkpoint: the preview's Schemas section lists all seven schemas and `TaskRead` shows the enum values.
3. The Problem schema and its responses. Type `Problem` (`type`, `title`, `status`, `detail`, `instance`, optional `errors` array of `{field, message}`). Then under `components.responses` type `Unauthorized` (with a `WWW-Authenticate` header), `NotFound` and `ValidationFailed`, all with only `application/problem+json` content that `$ref`s `Problem`. Say: "one error shape for the whole API; the client writes one handler." Checkpoint: `Problem` appears in Schemas and the three responses show up in the document's Responses.
4. The `/tasks` path. Under `paths:` type `/tasks` with `get` (`listTasks`: seven `$ref` parameters, then responses `200` `TaskPage`, `401`, `422`, `429`) and `post` (`createTask`: request body `TaskCreate`; `201` with a `Location` header and `TaskRead`; `401`; `422`). The parameters and the `429` response do not exist yet: leave the `$ref`s unresolved and say so. Paste `list-query-parameters` under `components.parameters` ("limit 1 to 100 default 20, offset, the filters, and the sort rule") and `other-problem-responses` under `components.responses` ("forbidden, conflict, too many requests, not ready"). Checkpoint: the preview shows `GET /tasks` with seven query parameters, and `POST /tasks` with `201` and `Location`; the unresolved-reference errors disappear.
5. The `/tasks/{task_id}` path. Type the shared `parameters` entry (`$ref` to `TaskId`), then `get`, `put` (`TaskReplace`, 200, 401, 404, 422), `patch` (`TaskUpdate`, same responses) and `delete` (`204`, 401, 404). Paste `task-path-parameter` under `components.parameters` ("integer, at least 1"). Say: "no 403 anywhere on these: someone else's task is a 404." Checkpoint: preview shows four operations on `/tasks/{task_id}` and the `404` responses read "No such resource, or it belongs to someone else."
6. Paste the remaining paths, one line each, from the finished file. After each paste the preview grows by that group:
   - `auth`: "register, login with a form because OAuth2 says so, refresh, logout; these four need no token."
   - `users`: "`/users/me`, the signed-in user."
   - `exports`: "create returns 202 and a Location, then poll, then download the CSV."
   - `admin`: "the only place a 403 appears."
   - `health`: "liveness and readiness; readiness can answer 503."
   Checkpoint: the preview shows 17 operations grouped under Health, Auth, Users, Tasks, Exports and Admin. Unresolved references to the next group's schemas remain.
7. Paste the remaining components, one line each: `security-scheme` ("password flow, token URL `/api/v1/auth/login`"), `export-path-parameter`, `user-and-token-schemas` ("user, create-user with its limits, token pair, refresh request") and `export-and-health-schemas` ("export status moves pending, running, done or failed"). Checkpoint: the preview shows no errors, and the Authorize button appears.
8. Check it. In the terminal run `uv run --project checks pytest checks/test_lab_03.py -v` from the repository root. Checkpoint: all tests pass, including "declares exactly the agreed operations". Then in the lab folder run `python serve.py` and open `http://127.0.0.1:8000/openapi.yaml`. Checkpoint: the YAML shows in the browser. Say: "from lab 4 on, the code has to match this file."

## Break it on purpose

- Do this before step 4, as a cut-in: in a scratch file type the first draft the way many teams start: `/getTasks`, `/createTask`, `/deleteTask?id=42`, all `POST`, all answering `200` with `{"success": false}` on errors. Ask the audience: what is wrong? Then refactor it on camera: nouns not verbs, the right method per action, ids in the path, real status codes. Say: "same API, but now a client can guess the next URL." Checkpoint: the scratch file ends up with `GET /tasks`, `POST /tasks`, `DELETE /tasks/{task_id}`.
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
