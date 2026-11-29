# Lab 2: HTTP

A small notes API written with only the Python standard library, so you can see
what actually travels over the wire before any framework hides it. You build it
up one behaviour at a time: status codes, headers, content negotiation, wrong
methods, caching with ETags, and HEAD. Notes are kept in memory and reset
whenever the server restarts.

## What it offers

| Method and path | Purpose |
|---|---|
| `GET /health` | Is the server up? |
| `GET /notes` | List notes (JSON, or plain text with `Accept: text/plain`) |
| `POST /notes` | Create a note from `{"text": "..."}` (answers `201` with a `Location` header) |
| `GET /notes/{id}` | Read one note, with an `ETag`; answers `304` to a matching `If-None-Match` |
| `HEAD /notes/{id}` | The headers of the GET, without the body |

Anything else on a known path answers `405` with an `Allow` header; an `Accept`
the server cannot satisfy answers `406`; a broken body answers `400`.

## Start it

From this folder:

```
python server.py
```

The server listens on port 8000. To use another port, set `API_PORT` first:
`$env:API_PORT = "8001"` in PowerShell, or `export API_PORT=8001` in bash or zsh.

## See it working

With the server running, send requests from a second terminal. `curl -i` prints
the status line and headers as well as the body:

```
curl -i http://127.0.0.1:8000/health
curl -i -X POST http://127.0.0.1:8000/notes -H "Content-Type: application/json" -d '{"text":"milk"}'
curl -i http://127.0.0.1:8000/notes/1 -H "Accept: text/plain"
```

In PowerShell type `curl.exe` (plain `curl` is a different command there) and
escape the quotes inside the JSON body, with no spaces in it:

```
curl.exe -i -X POST http://127.0.0.1:8000/notes -H "Content-Type: application/json" -d '{\"text\":\"milk\"}'
```

Prefer an editor over a terminal? Open `requests.http` in VS Code (REST Client
extension) or a JetBrains IDE and send the same requests with a click.

## Reset

Stop the server with Ctrl+C and start it again. There is nothing else to clean up.
