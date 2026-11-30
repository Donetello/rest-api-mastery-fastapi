"""A notes API that shows what really travels over HTTP, standard library only.

Run it with:  python server.py
It listens on the port in the API_PORT environment variable (default 8000).
Notes live in memory, so they reset every time the server restarts.
"""

import hashlib
import json
import os
import re
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

notes: dict[int, dict] = {}  # the "database": id -> {"id": ..., "text": ...}
next_id = 1

NOTE_PATH = re.compile(r"^/notes/(\d+)$")  # matches /notes/7 and captures "7"


class NoteHandler(BaseHTTPRequestHandler):
    """One instance of this class handles one HTTP request."""

    protocol_version = "HTTP/1.1"  # keep the connection open, so Content-Length really matters

    def handle_request(self) -> None:
        try:
            self.route()
        except Exception:  # last resort: anything unexpected becomes a 500
            traceback.print_exc()
            self.send_bytes(500, b'{"error": "server error"}', "application/json")

    # Python calls do_<METHOD> for each HTTP method; we send them all to one place.
    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = handle_request

    def route(self) -> None:
        body = self.read_body()
        if body is None:
            self.close_connection = True
            self.send_json(400, {"error": "Content-Length must be a number"})
            return
        path = self.path.split("?")[0]
        match = NOTE_PATH.match(path)
        allowed = {"/health": ["GET", "HEAD"], "/notes": ["GET", "HEAD", "POST"]}.get(path)
        if match:
            allowed = ["GET", "HEAD"]
        if allowed is None:
            self.send_json(404, {"error": "no such path"})
        elif self.command not in allowed:
            self.send_json(405, {"error": "method not allowed"}, Allow=", ".join(allowed))
        elif path == "/health":
            self.send_json(200, {"status": "ok"})
        elif path == "/notes" and self.command == "POST":
            self.create_note(body)
        elif path == "/notes":
            self.send_negotiated(list(notes.values()))
        elif int(match.group(1)) in notes:
            self.show_note(notes[int(match.group(1))])
        else:
            self.send_json(404, {"error": "note not found"})

    # --- one function per operation ---

    def create_note(self, body: bytes) -> None:
        global next_id
        try:
            data = json.loads(body.decode("utf-8"))
        except ValueError:  # bad JSON, and bytes that are not UTF-8, both land here
            self.send_json(400, {"error": "body must be valid JSON"})
            return
        if not isinstance(data, dict) or not isinstance(data.get("text"), str) or not data["text"]:
            self.send_json(400, {"error": 'send JSON like {"text": "..."}'})
            return
        note = {"id": next_id, "text": data["text"]}
        notes[next_id] = note
        next_id += 1
        self.send_json(201, note, Location=f"/notes/{note['id']}")

    def show_note(self, note: dict) -> None:
        etag = '"' + hashlib.sha256(json.dumps(note).encode()).hexdigest()[:16] + '"'
        if self.headers.get("If-None-Match") == etag:
            self.send_bytes(304, b"", "application/json", ETag=etag)  # "you already have it"
        else:
            self.send_negotiated(note, ETag=etag)

    # --- helpers ---

    def read_body(self) -> bytes | None:
        """Return the request body, or None if Content-Length is not a valid number."""
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        return self.rfile.read(length) if length >= 0 else None

    def send_negotiated(self, payload: dict | list, **headers: str) -> None:
        """Answer in the format the Accept header asks for: JSON, plain text, or 406."""
        for part in self.headers.get("Accept", "*/*").split(","):
            kind = part.split(";")[0].strip()
            if kind in ("application/json", "application/*", "*/*"):
                self.send_json(200, payload, **headers)
                return
            if kind == "text/plain":
                notes_list = payload if isinstance(payload, list) else [payload]
                text = "\n".join(f"{n['id']}: {n['text']}" for n in notes_list)
                self.send_bytes(200, text.encode("utf-8"), "text/plain; charset=utf-8", **headers)
                return
        self.send_json(406, {"error": "I can answer application/json or text/plain"})

    def send_json(self, status: int, payload: object, **headers: str) -> None:
        self.send_bytes(status, json.dumps(payload).encode("utf-8"), "application/json", **headers)

    def send_bytes(self, status: int, data: bytes, content_type: str, **headers: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":  # HEAD gets the same headers, but never a body
            self.wfile.write(data)


if __name__ == "__main__":
    port = int(os.environ.get("API_PORT", "8000"))
    print(f"Notes API on http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), NoteHandler).serve_forever()
