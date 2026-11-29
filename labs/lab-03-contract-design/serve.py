"""Serve this folder over HTTP so the contract can be opened at /openapi.yaml.

Standard library only. The port comes from API_PORT (default 8000).
"""

import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

port = int(os.environ.get("API_PORT", "8000"))
handler = partial(SimpleHTTPRequestHandler, directory=os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    print(f"Serving the contract at http://127.0.0.1:{port}/openapi.yaml")
    ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()
