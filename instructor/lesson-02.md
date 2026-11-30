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

- Plain text over TCP: request line, headers, blank line, body. Keyword: the wire.
- Methods: GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS; safe versus idempotent. Keyword: lesson 1 recap.
- Status families: 2xx worked, 3xx look elsewhere, 4xx you erred, 5xx we erred. Keyword: who is to blame.
- Codes to pick: 200, 201, 204, 304, 400, 404, 405, 406, 500. Keyword: know them by heart.
- Headers that matter: `Content-Type`, `Location`, `Accept`, `Allow`, `ETag`, `If-None-Match`. Keyword: metadata.
- `Content-Length` tells the client where the body ends; missing, it waits. Keyword: keep-alive.
- Negotiation: `Accept` asks, the server picks or answers `406`. Keyword: `Content-Type` is the answer.
- ETag: a fingerprint; `If-None-Match` gets `304` and no body. Keyword: saves bandwidth, not a round trip.
- `405` versus `404`: the path exists, the method does not. Keyword: `Allow`.
- HEAD: GET without the body, same headers. Keyword: cheap check. Java: `do_GET` is `doGet`.

## Lab walkthrough

Type in this order. Each step ends with a command in the client terminal and the output the student should see (`curl -i`; Windows PowerShell: `curl.exe -i`). Say: "the server prints nothing clever, the interesting part is the bytes."

1. Skeleton and `/health`.
   - **Type:** the imports (`hashlib`, `json`, `os`, `re`, `traceback`, `http.server`), the `notes` dict and `next_id`, `NoteHandler(BaseHTTPRequestHandler)` with `protocol_version = "HTTP/1.1"`, `handle_request` (calls `self.route()`, catches `Exception`, prints the traceback, answers 500), the `do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = handle_request` line, and a first `route`: `path = self.path.split("?")[0]`, then `if path == "/health"` answers `{"status": "ok"}`, `else` answers 404 `{"error": "no such path"}`. Then `send_json` (calls `send_bytes` with `json.dumps(...).encode("utf-8")` and `"application/json"`), `send_bytes` (status, `Content-Type`, `Content-Length`, extra headers from `**headers`, `end_headers`, then `self.wfile.write(data)`), and the `__main__` block. Run `python server.py` and `curl -i http://127.0.0.1:8000/health`.
   - **Say:** "these are the bytes."
   - **See:** `HTTP/1.1 200 OK`, `Content-Type: application/json`, `Content-Length: 16`, body `{"status": "ok"}`; point at each header.
2. List notes.
   - **Type:** in `route`, add `elif path == "/notes":` answering `self.send_json(200, list(notes.values()))`. Run `curl -i http://127.0.0.1:8000/notes`.
   - **Say:** "an empty collection is still a 200."
   - **See:** `200`, body `[]`.
3. Create a note.
   - **Type:** in `route`, add `body = self.read_body()` as its first line, and, above the `/notes` list branch, `elif path == "/notes" and self.command == "POST": self.create_note(body)`. Type `read_body(self) -> bytes`: `length = int(self.headers.get("Content-Length", "0"))`, `return self.rfile.read(length)` (no guards yet). Type `create_note(self, body: bytes)`: `global next_id`, `data = json.loads(body.decode("utf-8"))` (no `try` yet), the `isinstance` check that `data` is a dict with a non-empty string `text` (else 400 `send JSON like {"text": "..."}`), build `note`, store it, `next_id += 1`, `self.send_json(201, note, Location=f"/notes/{note['id']}")`. Run `curl -i -X POST http://127.0.0.1:8000/notes -H "Content-Type: application/json" -d '{"text":"milk"}'`, then the list again.
   - **Say:** "created, and here is where."
   - **See:** `201 Created`, `Location: /notes/1`, body `{"id": 1, "text": "milk"}`; the list now holds one note.
4. One note.
   - **Type:** under the imports `NOTE_PATH = re.compile(r"^/notes/(\d+)$")`. In `route`, after `path`, add `match = NOTE_PATH.match(path)`; before the final `else`, add `elif match and int(match.group(1)) in notes: self.show_note(notes[int(match.group(1))])`. Type `show_note(self, note: dict)` with just `self.send_json(200, note)` for now. Run `curl -i http://127.0.0.1:8000/notes/1`, then `curl -i http://127.0.0.1:8000/notes/99`.
   - **Say:** "the id lives in the path."
   - **See:** `200` and the note; then `404` with `{"error": "no such path"}` (step 6 sharpens this message).
5. Content negotiation.
   - **Type:** `send_negotiated(self, payload: dict | list, **headers: str)`: loop over `self.headers.get("Accept", "*/*").split(",")`, `kind = part.split(";")[0].strip()`; JSON kinds (`application/json`, `application/*`, `*/*`) answer `send_json(200, payload, **headers)`; `text/plain` builds one `id: text` line per note and answers `send_bytes(200, ..., "text/plain; charset=utf-8", **headers)`; after the loop answer 406 `I can answer application/json or text/plain`. Swap it in: the `/notes` list branch calls `self.send_negotiated(list(notes.values()))`, and `show_note` ends with `self.send_negotiated(note)`. Run `curl -i http://127.0.0.1:8000/notes/1 -H "Accept: text/plain"`, then `curl -i http://127.0.0.1:8000/notes -H "Accept: image/png"`.
   - **Say:** "no q-values here, real servers parse them."
   - **See:** `Content-Type: text/plain; charset=utf-8` and body `1: milk`; then `406 Not Acceptable`.
6. Wrong method.
   - **Type:** in `route`, after `match`, add `allowed = {"/health": ["GET", "HEAD"], "/notes": ["GET", "HEAD", "POST"]}.get(path)` and `if match: allowed = ["GET", "HEAD"]`. Rewrite the start of the `if` chain: `if allowed is None:` answers 404 `no such path` (replacing the old `/health`-or-else 404 at the top), then `elif self.command not in allowed:` answers `self.send_json(405, {"error": "method not allowed"}, Allow=", ".join(allowed))`, then the existing branches (`elif path == "/health"`, the POST, the list), and change the note branch to `elif int(match.group(1)) in notes:` (no `match and`, since `allowed` already rules out a missing match) with the final `else` answering 404 `note not found`. Run `curl -i -X PATCH http://127.0.0.1:8000/notes`, then `curl -i http://127.0.0.1:8000/nope`.
   - **Say:** "the path exists, the method does not."
   - **See:** `405 Method Not Allowed` and `Allow: GET, HEAD, POST`; then `404`, to contrast.
7. ETag and `304`.
   - **Type:** in `show_note`, before the `send_negotiated` call, add `etag = '"' + hashlib.sha256(json.dumps(note).encode()).hexdigest()[:16] + '"'`, then `if self.headers.get("If-None-Match") == etag:` answer `self.send_bytes(304, b"", "application/json", ETag=etag)`, `else:` answer `self.send_negotiated(note, ETag=etag)`. Run `curl -i http://127.0.0.1:8000/notes/1`, copy the ETag, then `curl -i http://127.0.0.1:8000/notes/1 -H 'If-None-Match: "4f132477f822229d"'` (PowerShell: `-H 'If-None-Match: \"4f132477f822229d\"'`).
   - **Say:** "same fingerprint, nothing to send."
   - **See:** an `ETag: "4f132477f822229d"` header (same value for the same note); then `304 Not Modified`, `Content-Length: 0`, no body.
8. HEAD.
   - **Type:** in `send_bytes`, wrap the final `self.wfile.write(data)` in `if self.command != "HEAD":` (the `do_HEAD` alias is already there from step 1). Run `curl -I http://127.0.0.1:8000/notes/1`.
   - **Say:** "same headers, no body."
   - **See:** the same `200` headers as the GET including `Content-Length: 25`, and no body.

The 400 guard and the `Content-Length` demo are typed in the next section.

## Break it on purpose

- Invalid JSON, crash then fix. Run `curl -i -X POST http://127.0.0.1:8000/notes -H "Content-Type: application/json" -d '{oops'`. Checkpoint: `500 Internal Server Error` and a `JSONDecodeError` traceback in the server terminal. Say: "the client sent garbage, so the blame is the client's: that is a 4xx, not a 5xx." Fix in three edits, in this order:
  1. In `create_note`, wrap the `json.loads(...)` line in `try:` / `except ValueError:` (bad JSON and bytes that are not UTF-8 both raise it), answering `self.send_json(400, {"error": "body must be valid JSON"})` and `return`.
  2. In `read_body`, change the signature to `-> bytes | None`; wrap the `int(...)` line in `try:` / `except ValueError: return None`; end with `return self.rfile.read(length) if length >= 0 else None` (a non-numeric or negative `Content-Length` is a client error, not a crash).
  3. In `route`, right after `body = self.read_body()`, add `if body is None:` with `self.close_connection = True` (the body was never read, so the connection cannot be reused), `self.send_json(400, {"error": "Content-Length must be a number"})` and `return`.

  Restart, run the same curl. Checkpoint: `400 Bad Request`, `{"error": "body must be valid JSON"}`. Optional: `curl -i -X POST http://127.0.0.1:8000/notes -H "Content-Length: abc"` gives `400` and `Content-Length must be a number`.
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
