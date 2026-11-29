# Lab 1 worksheet: judge the bookstore API

Run `python server.py`, try each endpoint in Postman, then fill in the two blank
columns for every row.

- **REST constraints** to check against: client-server, stateless, cacheable,
  uniform interface (resources identified by URL, manipulated through
  representations), layered system.
- **Richardson maturity level:** 0 = one URL, one verb for everything;
  1 = separate resources (URLs); 2 = correct HTTP verbs and status codes;
  3 = hypermedia links in responses.

| # | Endpoint | Which REST constraints does it follow or break? | Richardson level (0-3) |
|---|---|---|---|
| 1 | `GET /books` | | |
| 2 | `POST /books` | | |
| 3 | `GET /books/{id}` | | |
| 4 | `PUT /books/{id}` | | |
| 5 | `DELETE /books/{id}` | | |
| 6 | `GET /health` | | |
| 7 | `POST /getBookById` | | |

Bonus: how would you rewrite endpoint 7 so it is RESTful?
