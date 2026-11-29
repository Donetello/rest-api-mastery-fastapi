# Lesson 01: REST fundamentals

## Outcome

The student can name the REST constraints and the Richardson maturity levels, and can say why `POST /getBookById` is wrong and what the RESTful version looks like.

## Before recording

- Start folder: `labs/lab-01-rest-fundamentals` (no earlier lesson exists, so this lab is the start). No starter files.
- Run `python server.py` from that folder; Postman open with `lab-01.postman_collection.json` imported, `baseUrl` set to `http://127.0.0.1:8000`.
- Reset: stop the server with Ctrl+C and start it again (books are in memory).
- On screen: editor with `server.py`, Postman, a browser tab on `http://127.0.0.1:8000/books`.
- Rehearse the lab once on Windows.

## Opening

- "Every app on your phone is talking to an API right now; by lesson 20 you'll have built one you could put your name on."
- Today: what REST means, then poke a live API and judge it.

## Concepts

- API as a contract between two programs; analogy: restaurant menu and waiter.
- Client-server: separate concerns, evolve independently.
- Stateless: each request carries everything; server remembers nothing between calls. Why it scales.
- Cacheable: responses say if they can be reused.
- Uniform interface: nouns in URLs, verbs from HTTP, representations (JSON).
- Layered system: proxies, gateways, client cannot tell.
- Richardson levels: 0 one door for everything, 1 resources, 2 verbs and status codes, 3 hypermedia.
- Safe vs idempotent: GET safe; PUT and DELETE idempotent; POST neither.
- Status codes to know: 200, 201 + Location, 204, 400, 404.
- Our API sits at level 2; mention level 3 exists, rarely worth it.

## Lab walkthrough

1. Open `server.py`; point at the `books` dictionary. Say: "our fake database, three books". Checkpoint: browser shows the JSON array at `/books` after step 3.
2. Walk the `BookHandler` class: `do_GET`, `do_POST`, `do_PUT`, `do_DELETE` match the HTTP methods (Java: like `doGet` in a servlet). Checkpoint: student can find where each verb is handled.
3. Run `python server.py`. Checkpoint: terminal prints "Bookstore API on http://127.0.0.1:8000"; browser `/health` shows `{"status": "ok"}`.
4. Postman: "List books". Checkpoint: `200`, array of three books.
5. Postman: "Get one book" with id 1, then change to id 99. Checkpoint: `200`, then `404` with an error body.
6. Postman: "Create book". Open Headers tab. Checkpoint: `201` and `Location: /books/4`; follow it with a GET.
7. Postman: "Replace book" (PUT). Checkpoint: `200`, body shows new title, same id.
8. Postman: "Delete book". Checkpoint: `204`, empty body; list shows one fewer book.
9. Hand over the worksheet: pause the video, classify all seven endpoints. Answers below.

Worksheet answers (instructor only):

| # | Endpoint | Constraints | Level |
|---|---|---|---|
| 1 | `GET /books` | Uniform interface, stateless, cacheable (safe read) | 2 |
| 2 | `POST /books` | Uniform interface, stateless; not cacheable; 201 + Location | 2 |
| 3 | `GET /books/{id}` | Resource has its own URL, cacheable, stateless | 2 |
| 4 | `PUT /books/{id}` | Idempotent replace, stateless, right verb | 2 |
| 5 | `DELETE /books/{id}` | Idempotent, 204 | 2 |
| 6 | `GET /health` | Follows constraints, but is an operational endpoint, not a resource | 1 to 2 (either is defensible; accept with a reason) |
| 7 | `POST /getBookById` | Breaks uniform interface: verb in the URL, POST used for a read, so not cacheable and not safe-by-contract | 0 |

Bonus answer: `GET /books/{id}`.

## Break it on purpose

- Call `POST /getBookById` with `{"id": 1}`: it works, so why is it wrong? Verb in URL, POST for a read (no caching, no bookmarking, id hidden in body), one-off convention clients must learn.
- Send `DELETE /books/4` twice. First `204`, second `404`. Discuss idempotency: the server state is the same after both calls even though the status differs. Compare with sending `POST /books` twice: two books.

## Recap and next lesson

- REST is a set of constraints, not a protocol; most "REST APIs" are level 2.
- Nouns in URLs, verbs from HTTP, status codes tell the outcome.
- Safe and idempotent methods let clients retry.
- Next: what actually travels over the wire, HTTP itself.

## Timing

- Opening: 2 min
- Concepts: 10 min
- Lab walkthrough: 15 min
- Break it on purpose: 4 min
- Recap and next lesson: 2 min
