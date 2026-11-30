"""Write openapi.json: the documentation the application generates about itself.

Usage: python -m scripts.export_openapi [path]     (default: openapi.json)

It needs no database and no running server: building the app is enough. The file is the same
every time (sorted keys, no timestamps), so a change in it is always a change in the API.
"""

import json
import os
import sys
from pathlib import Path

# Settings refuse to load without a key; a document needs none, so a placeholder will do.
os.environ.setdefault("SECRET_KEY", "openapi-export-placeholder-not-a-real-key")

from app.main import create_app  # noqa: E402  (after the line above, on purpose)


def render_document() -> str:
    document = create_app().openapi()
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    target = Path(argv[0]) if argv else Path("openapi.json")
    target.write_bytes(render_document().encode("utf-8"))  # bytes: the same file on every system
    print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
