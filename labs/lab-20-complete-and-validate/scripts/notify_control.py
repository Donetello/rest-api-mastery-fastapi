"""Make the notification service (the stand-in for somebody else's API) misbehave, or look at it.

Usage (from the lab folder):
    python -m scripts.notify_control show
    python -m scripts.notify_control reset
    python -m scripts.notify_control fail_next=2             # the next 2 calls get a 503
    python -m scripts.notify_control fail_next=5 fail_status=400
    python -m scripts.notify_control delay_ms=10000          # every answer takes 10 seconds
The service is found at http://127.0.0.1:$NOTIFY_PORT (8100 when the variable is not set).
"""

import os
import sys

import httpx

URL = f"http://127.0.0.1:{os.environ.get('NOTIFY_PORT', '8100')}/_control"
SETTINGS = ("fail_next", "fail_status", "delay_ms")


def main(argv: list[str]) -> int:
    body: dict[str, object] = {}
    for word in argv:
        name, _, value = word.partition("=")
        if name == "reset" and not value:
            body["reset"] = True
        elif name in SETTINGS and value.isdigit():
            body[name] = int(value)
        elif word != "show":
            print(__doc__)
            return 2
    response = httpx.post(URL, json=body, timeout=5) if body else httpx.get(URL, timeout=5)
    response.raise_for_status()
    print(response.json())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
