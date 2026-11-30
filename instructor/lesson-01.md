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

1. The data.
   - **Type:** nothing; open `server.py` and point at the `books` dictionary.
   - **Say:** "our fake database, three books."
   - **See:** the dictionary with three books; the browser shows them as a JSON array at `/books` after step 3.
2. The handler.
   - **Type:** nothing; walk the `BookHandler` class: `do_GET`, `do_POST`, `do_PUT`, `do_DELETE` match the HTTP methods (Java: like `doGet` in a servlet).
   - **Say:** "one method per verb."
   - **See:** the student can find where each verb is handled.
3. Run it.
   - **Type:** `python server.py`.
   - **Say:** "a real server, nothing hidden."
   - **See:** the terminal prints "Bookstore API on http://127.0.0.1:8000"; the browser at `/health` shows `{"status": "ok"}`.
4. List books.
   - **Type:** nothing; in Postman send "List books".
   - **Say:** "a collection is a noun."
   - **See:** `200` and an array of three books.
5. One book.
   - **Type:** nothing; in Postman send "Get one book" with id 1, then change the id to 99.
   - **Say:** "an id in the path."
   - **See:** `200`, then `404` with an error body.
6. Create a book.
   - **Type:** nothing; in Postman send "Create book" and open the Headers tab.
   - **Say:** "created, and here is where."
   - **See:** `201` and `Location: /books/4`; follow it with a GET.
7. Replace a book.
   - **Type:** nothing; in Postman send "Replace book" (PUT).
   - **Say:** "replace means send it all."
   - **See:** `200`, the body shows the new title and the same id.
8. Delete a book.
   - **Type:** nothing; in Postman send "Delete book".
   - **Say:** "gone, nothing left to say."
   - **See:** `204` with an empty body; the list shows one book fewer.
9. The worksheet.
   - **Type:** nothing; hand over the worksheet and pause the video.
   - **Say:** "classify all seven endpoints."
   - **See:** the students' answers against the table below (instructor only).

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
