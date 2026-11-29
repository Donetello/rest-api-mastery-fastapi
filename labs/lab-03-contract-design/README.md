# Lab 3: Contract design

No code yet. You design the Task Management API as an OpenAPI 3.1 contract,
`openapi.yaml`, and every later lab is built and checked against it. You get
URLs, methods, status codes, schemas and the error format right on paper (in
YAML) when changing them is free.

## What it contains

| File | Purpose |
|---|---|
| `openapi.yaml` | The contract: 17 operations under the server URL `/api/v1` |
| `design-notes.md` | Why: resource naming, PUT vs PATCH, 404 vs 403, integer ids, paging, versioning, exports |
| `serve.py` | Serves this folder so the contract can be opened over HTTP (standard library only) |

The operations: health and readiness, register, login, refresh and logout, the
current user, task list and CRUD, task exports (a sub-resource that answers
`202`), and the admin user list. Every error is `application/problem+json`.

## Start it

From this folder:

```
python serve.py
```

The contract is then at <http://127.0.0.1:8000/openapi.yaml>. To use another
port, set `API_PORT` first: `$env:API_PORT = "8001"` in PowerShell, or
`export API_PORT=8001` in bash or zsh.

## See it working

Paste the contents of `openapi.yaml` into <https://editor.swagger.io> (or open
the file in a VS Code or JetBrains OpenAPI preview) to browse the operations
and schemas as documentation. The editor shows an error panel if the file is
not valid OpenAPI.

To validate it from the command line, from the repository root:

```
uv run --project checks pytest checks/test_lab_03.py -v
```

## Reset

Stop the server with Ctrl+C. Nothing else runs and nothing is stored.
