# Lesson 02: HTTP

## Outcome

The student can read a raw HTTP request and response, choose the right method and status code, and explain content negotiation, ETag caching and why a wrong method gets `405`.

## Before recording

- Start folder: an empty folder (the lab is built from nothing on camera). The reference end state is `labs/lab-02-http`; keep it open in a second window to check against. No starter files.
- Reset: stop the server with Ctrl+C, delete `server.py` and start over (notes are in memory, so a restart is enough between takes).
- On screen: empty editor, two terminals (server, client). Optionally `labs/lab-02-http/requests.http` open in a REST client for viewers who prefer it.
- PowerShell: type `curl.exe`, not `curl`, and write JSON bodies as `'{\"text\":\"milk\"}'` with no spaces inside. bash and zsh: `curl` and `'{"text":"milk"}'`.
- Rehearse the lab once on Windows.

## Opening

- "Before any framework, let's read what actually goes over the wire."
- Today: one request, one response, every part named; then build a tiny server that speaks it.

## Concepts

- HTTP is text over a TCP connection: request line, headers, blank line, optional body.
- Request line: method, path, version. Response: status line, headers, body.
- Methods: GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS. Safe vs idempotent (recap lesson 1).
- Status families: 2xx worked, 3xx look elsewhere or reuse, 4xx you erred, 5xx we erred. Pick codes: 200, 201, 204, 304, 400, 404, 405, 406, 500.
- Headers that matter: `Content-Type`, `Content-Length`, `Location`, `Accept`, `Allow`, `ETag`, `If-None-Match`.
- `Content-Length`: how the client knows the body ended; with keep-alive, missing means waiting.
- Content negotiation: client says `Accept`, server picks or answers `406`. `Content-Type` is the server's answer.
- Caching with ETag: a fingerprint of the representation; `If-None-Match` then `304`, no body. Saves bandwidth, not a round trip.
- `405` vs `404`: the path exists, the method does not; `Allow` tells the client what does work.
- HEAD: GET without the body. Same headers, cheap check.
- Java analogy: `do_GET` is `doGet` in a servlet; one handler instance per request.

## Lab walkthrough

Type in this order. Each step ends with a command in the client terminal and the output the student should see (`curl -i`; Windows PowerShell: `curl.exe -i`). Say: "the server prints nothing clever, the interesting part is the bytes."

1. Skeleton and `/health`. Type: imports, `notes` dict and `next_id`, `NoteHandler(BaseHTTPRequestHandler)` with `protocol_version = "HTTP/1.1"`, `handle_request` (calls `route`, catches `Exception`, prints the traceback, answers 500), the `do_GET = do_HEAD = ... = handle_request` line, a first `route` that only answers `/health`, `send_json`, `send_bytes`, and the `__main__` block. Run `python server.py`. Run `curl -i http://127.0.0.1:8000/health`. Checkpoint: `HTTP/1.1 200 OK`, `Content-Type: application/json`, `Content-Length: 16`, body `{"status": "ok"}`. Point at each header: "these are the bytes."
2. List notes. Add the `/notes` branch to `route`: `self.send_json(200, list(notes.values()))`. Run `curl -i http://127.0.0.1:8000/notes`. Checkpoint: `200`, body `[]`.
3. Create a note. Type `read_body` (without the `ValueError` guard yet), the `POST` branch and `create_note` (no `try` yet; keep the `isinstance` check). Run `curl -i -X POST http://127.0.0.1:8000/notes -H "Content-Type: application/json" -d '{"text":"milk"}'`. Checkpoint: `201 Created`, `Location: /notes/1`, body `{"id": 1, "text": "milk"}`. Run the list again: one note.
4. One note. Type `NOTE_PATH`, the `match` in `route`, `show_note` (plain `send_json(200, note)` for now) and the 404 branch. Run `curl -i http://127.0.0.1:8000/notes/1`. Checkpoint: `200` and the note. Then `curl -i http://127.0.0.1:8000/notes/99`: `404`, `{"error": "note not found"}`.
5. Content negotiation. Type `send_negotiated`, swap it in for the list and the single note. Run `curl -i http://127.0.0.1:8000/notes/1 -H "Accept: text/plain"`. Checkpoint: `Content-Type: text/plain; charset=utf-8`, body `1: milk`. Then `curl -i http://127.0.0.1:8000/notes -H "Accept: image/png"`. Checkpoint: `406 Not Acceptable`. Say: "no q-values here, real servers parse them."
6. Wrong method. Type the `allowed` lookup, the `if match` override and the `405` branch with `Allow`. Run `curl -i -X PATCH http://127.0.0.1:8000/notes`. Checkpoint: `405 Method Not Allowed` and `Allow: GET, HEAD, POST`. Then `curl -i http://127.0.0.1:8000/nope`: `404`, to contrast.
7. ETag and `304`. Type the `etag` line and the `If-None-Match` branch in `show_note`. Run `curl -i http://127.0.0.1:8000/notes/1`. Checkpoint: an `ETag: "4f132477f822229d"` header (same value for the same note). Copy it and run `curl -i http://127.0.0.1:8000/notes/1 -H 'If-None-Match: "4f132477f822229d"'` (PowerShell: `-H 'If-None-Match: \"4f132477f822229d\"'`). Checkpoint: `304 Not Modified`, `Content-Length: 0`, no body.
8. HEAD. Type the `if self.command != "HEAD":` guard in `send_bytes` (the `do_HEAD` alias is already there from step 1). Run `curl -I http://127.0.0.1:8000/notes/1`. Checkpoint: the same `200` headers as the GET including `Content-Length: 25`, and no body. Say: "same headers, no body."

The 400 guard and the `Content-Length` demo are typed in the next section.

## Break it on purpose

- Invalid JSON, crash then fix. Run `curl -i -X POST http://127.0.0.1:8000/notes -H "Content-Type: application/json" -d '{oops'`. Checkpoint: `500 Internal Server Error` and a `JSONDecodeError` traceback in the server terminal. Say: "the client sent garbage, so the blame is the client's: that is a 4xx, not a 5xx." Fix: wrap the `json.loads(...)` in `create_note` in `try` / `except ValueError`, answer `400`. Add the same guard to `read_body` (a non-numeric `Content-Length` or invalid UTF-8 must also give `400`, never a crash). Restart, run the same curl. Checkpoint: `400 Bad Request`, `{"error": "body must be valid JSON"}`.
- Forget `Content-Length`, watch curl hang. Comment out the `Content-Length` line in `send_bytes`, restart, run `curl -i http://127.0.0.1:8000/health`. Checkpoint: headers and body appear, but curl does not return; the connection is kept open and the client cannot tell the body is over. Ctrl+C curl, uncomment the line, restart. Say: "length tells the client where the message ends."

## Recap and next lesson

- A request is a method, a path, headers and maybe a body; a response is a status, headers and maybe a body.
- Status codes and headers carry meaning: `201` plus `Location`, `405` plus `Allow`, `304` plus `ETag`.
- Clients ask with `Accept`, servers answer with `Content-Type`; garbage in is a `400`, not a crash.
- Next: designing the contract for the API we will build, before writing any more code.

## Timing

- Opening: 2 min
- Concepts: 9 min
- Lab walkthrough: 15 min
- Break it on purpose: 4 min
- Recap and next lesson: 2 min
