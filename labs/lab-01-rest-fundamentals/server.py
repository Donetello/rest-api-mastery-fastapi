"""A tiny bookstore API using only the Python standard library.

Run it with:  python server.py
It listens on the port in the API_PORT environment variable (default 8000).
Books live in memory, so they reset every time the server restarts.
"""

import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# The "database": a dictionary from id to book, with three dummy books to start.
books: dict[int, dict] = {
    1: {"id": 1, "title": "The Pragmatic Programmer", "author": "Andrew Hunt"},
    2: {"id": 2, "title": "Clean Code", "author": "Robert C. Martin"},
    3: {"id": 3, "title": "Designing Data-Intensive Applications", "author": "Martin Kleppmann"},
}
next_id = 4

BOOK_PATH = re.compile(r"^/books/(\d+)$")  # matches /books/7 and captures "7"


class BookHandler(BaseHTTPRequestHandler):
    """One instance of this class handles one HTTP request."""

    # Python calls do_GET, do_POST, ... for the matching HTTP method.
    def do_GET(self) -> None:
        match = BOOK_PATH.match(self.path)
        if self.path == "/health":
            self.send_json(200, {"status": "ok"})
        elif self.path == "/books":
            self.send_json(200, list(books.values()))
        elif match:
            self.show_book(int(match.group(1)))
        else:
            self.send_json(404, {"error": "no such path"})

    def do_POST(self) -> None:
        if self.path == "/books":
            self.create_book()
        elif self.path == "/getBookById":
            self.get_book_by_id()
        else:
            self.send_json(404, {"error": "no such path"})

    def do_PUT(self) -> None:
        match = BOOK_PATH.match(self.path)
        if match:
            self.replace_book(int(match.group(1)))
        else:
            self.send_json(404, {"error": "no such path"})

    def do_DELETE(self) -> None:
        match = BOOK_PATH.match(self.path)
        if match:
            self.delete_book(int(match.group(1)))
        else:
            self.send_json(404, {"error": "no such path"})

    # --- one function per operation ---

    def show_book(self, book_id: int) -> None:
        if book_id in books:
            self.send_json(200, books[book_id])
        else:
            self.send_json(404, {"error": "book not found"})

    def create_book(self) -> None:
        global next_id
        data = self.read_book_fields()
        if data is None:
            return
        book = {"id": next_id, **data}
        books[next_id] = book
        next_id += 1
        self.send_json(201, book, location=f"/books/{book['id']}")

    def replace_book(self, book_id: int) -> None:
        if book_id not in books:
            self.send_json(404, {"error": "book not found"})
            return
        data = self.read_book_fields()
        if data is None:
            return
        books[book_id] = {"id": book_id, **data}
        self.send_json(200, books[book_id])

    def delete_book(self, book_id: int) -> None:
        if book_id in books:
            del books[book_id]
            self.send_response(204)  # 204 means "done, and there is nothing to send back"
            self.end_headers()
        else:
            self.send_json(404, {"error": "book not found"})

    def get_book_by_id(self) -> None:
        """The deliberately un-RESTful endpoint: a verb in the URL, and POST used for a read."""
        body = self.read_json()
        book_id = body.get("id") if isinstance(body, dict) else None
        book = books.get(book_id) if isinstance(book_id, int) else None
        if book:
            self.send_json(200, book)
        else:
            self.send_json(404, {"error": "book not found"})

    # --- helpers ---

    def read_json(self) -> object:
        """Return the parsed JSON request body, or None if it is missing or invalid."""
        length = int(self.headers.get("Content-Length", 0))
        try:
            return json.loads(self.rfile.read(length))
        except json.JSONDecodeError:
            return None

    def read_book_fields(self) -> dict | None:
        """Return {"title", "author"} from the body, or answer 400 and return None."""
        body = self.read_json()
        if not isinstance(body, dict) or not body.get("title") or not body.get("author"):
            self.send_json(400, {"error": "send JSON with a title and an author"})
            return None
        return {"title": body["title"], "author": body["author"]}

    def send_json(self, status: int, payload: object, location: str | None = None) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    port = int(os.environ.get("API_PORT", "8000"))
    print(f"Bookstore API on http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), BookHandler).serve_forever()
