# Versioning and managing this API

This is a walk-through document for lesson 17. It describes the policy the Task API follows; nothing in the code enforces
it. The facts it relies on: every route lives under `/api/v1`, and `contract/openapi.yaml` (version 1.1.0 at the time of
writing) is the promise the API is checked against.

## URL versioning

The major version is part of the path: `/api/v1/tasks`. A client picks a version by the URL it calls, and a different
version is a different URL, so two versions can run side by side. Rules:

- `/api/v1` keeps its promises for as long as it exists. Changes inside `v1` must not break a client that was written
  against the contract.
- A breaking change needs a new URL version, `/api/v2`. Both are served for a stated period.
- There is no `/api/v1.1`: the URL carries only the major version. Everything else is told by the contract version.
- Choosing the URL (not a header or a media type) is a trade-off: it is easy to see in a log, a browser and a Postman
  collection, and it is a bit less elegant than content negotiation. The course picked it for visibility.

## Breaking and non-breaking changes

A change is breaking when a client that worked yesterday can fail today without being changed. Judge from the client's side.

Breaking (needs `/api/v2`):

- Renaming or removing a response field: renaming `due_date` to `deadline` in `TaskRead` breaks every client that reads it.
- Changing a field's type or meaning: making `priority` a number instead of `low`, `medium` or `high`.
- Removing an operation or changing its status code: `POST /tasks` answering `200` instead of `201`.
- Making an optional request field required, or rejecting values that were accepted: requiring `description` on create,
  or lowering `title` from 200 to 100 characters.

Non-breaking (allowed inside `/api/v1`, in a new minor contract version):

- A new optional request field or query parameter: a `search` filter on `GET /tasks`.
- A new response field: clients must ignore fields they do not know. `TaskRead` could gain `completed_by`.
- A new operation: `GET /health/ready` (promised in the contract, built in lab 19).
- Documenting an answer the API already gave. Contract 1.1.0 added `429` and `422` responses to operations that
  already returned them; no client behaviour changed, so no new URL version.

Clients that break on unknown fields are broken themselves; say so in the documentation.

## Contract version and URL version

They answer different questions.

| | Example | Changes when |
|---|---|---|
| URL version | `/api/v1` | a change breaks clients (rare, planned, announced) |
| Contract version | `1.0.0`, then `1.1.0` in lab 16 | the document changes; semantic versioning |

The contract follows semantic versioning: patch for wording, minor for compatible additions (1.0.0 to 1.1.0 added
responses), major for a break. A major contract version means a new URL version: contract `2.0.0` is `/api/v2`. The API
reports the contract version it implements in `info.version` of `openapi.json`, and `contract/CHANGELOG.md` says what each
version changed and why.

## Announcing a deprecation

Deprecation is a promise to remove something later, made early. Announce it three ways, in this order of importance:
the changelog and the documentation, a direct message to known clients, and the response headers, which reach clients that
nobody remembers to e-mail.

- `Deprecation` ([RFC 9745](https://www.rfc-editor.org/rfc/rfc9745.html)): the date the resource was or will be
  deprecated, as a Structured Field date: an `@` and Unix time in seconds. `Deprecation: @1788134400` is 31 August 2026,
  00:00 UTC.
- `Sunset` ([RFC 8594](https://www.rfc-editor.org/rfc/rfc8594.html)): when the resource is expected to stop answering, as
  an HTTP date, not the `@` form: `Sunset: Fri, 31 Dec 2027 23:59:59 GMT`. It must not be earlier than the `Deprecation` date.
- `Link` with `rel="deprecation"` (and `rel="sunset"`) points to a page that explains the change and the migration.

A response from a deprecated `v1` could carry:

```
Deprecation: @1788134400
Sunset: Fri, 31 Dec 2027 23:59:59 GMT
Link: <https://taskapi.example/docs/migrate-to-v2>; rel="deprecation"; type="text/html"
```

After the sunset date the old URL may answer `410 Gone`. The headers are a signal for machines and logs, not a replacement for
telling people. Nothing in this lab sends them: `/api/v1` is not deprecated.

## What an API gateway adds

A gateway is a service in front of one or more APIs. It is good at the things every API needs and none wants to write twice:
offloading authentication (checking tokens or API keys once, at the edge), rate limiting and quotas per client, routing
(`/api/v1` to one service, `/api/v2` to another, and `/notifications` somewhere else), TLS, request logging and caching.
It does not replace the API's own checks. Authorization (whose task is this?) needs the data and stays in the application,
input validation still belongs to the API because it is the one that knows the rules, and a gateway cannot fix a bad
contract or make a breaking change safe. The API must also stay safe if the gateway is bypassed.
