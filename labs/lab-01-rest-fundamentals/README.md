# Lab 1: REST fundamentals

A small bookstore API written with only the Python standard library, so you can
focus on what REST is before any framework gets in the way. Books are kept in
memory (three are pre-loaded) and reset whenever the server restarts.

## What it offers

| Method and path | Purpose |
|---|---|
| `GET /health` | Is the server up? |
| `GET /books` | List all books |
| `POST /books` | Create a book (answers `201` with a `Location` header) |
| `GET /books/{id}` | Read one book |
| `PUT /books/{id}` | Replace a book |
| `DELETE /books/{id}` | Delete a book (answers `204`) |
| `POST /getBookById` | Deliberately un-RESTful: you will critique it |

## Start it

From this folder:

```
python server.py
```

The server listens on port 8000. To use another port, set `API_PORT` first:
`$env:API_PORT = "8001"` in PowerShell, or `export API_PORT=8001` in bash or zsh.

## See it working

Open `http://127.0.0.1:8000/books` in a browser, or import
`lab-01.postman_collection.json` into Postman and send each request.

Then fill in `worksheet.md`: classify each endpoint against the REST constraints
and the Richardson maturity levels.

## Reset

Stop the server with Ctrl+C and start it again. There is nothing else to clean up.
