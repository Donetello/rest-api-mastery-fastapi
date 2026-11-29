"""Fire several requests at the demo route at once and print how long they all took.

Usage: python stopwatch.py <sync|async|blocking> [count]
The server must be running; the port comes from API_PORT (default 8000).
"""

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import ProxyHandler, build_opener

PORT = os.environ.get("API_PORT", "8000")
OPENER = build_opener(ProxyHandler({}))


def call(url: str) -> int:
    with OPENER.open(url) as response:
        return response.status


def main(argv: list[str]) -> None:
    mode = argv[0] if argv else "async"
    count = int(argv[1]) if len(argv) > 1 else 5
    url = f"http://127.0.0.1:{PORT}/api/v1/demo/slow?mode={mode}"
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=count) as pool:
        statuses = list(pool.map(call, [url] * count))
    elapsed = time.perf_counter() - started
    print(f"{count} requests, mode={mode}, statuses {sorted(set(statuses))}: {elapsed:.1f} s")


if __name__ == "__main__":
    main(sys.argv[1:])
