"""Ask the running API for one path and print the status, the headers that matter and the body.

Usage: python -m scripts.probe PATH [--request-id ID] [--grep TEXT]

Write PATH without its leading slash (api/v1/health/ready): Git Bash on Windows turns an argument
that starts with / into a Windows path before the script ever sees it.

The port comes from API_PORT (default 8000). --request-id sends that X-Request-ID; --grep prints
only the body lines that contain TEXT (for /metrics, which is long). The same command works in
PowerShell and bash, which `curl -i` and `curl -H` do not.
"""

import argparse
import os

import httpx

BASE_URL = f"http://127.0.0.1:{os.environ.get('API_PORT', '8000')}"
SHOWN = ("x-request-id", "x-cache", "x-ratelimit-remaining", "retry-after")  # headers worth a line


def main() -> None:
    parser = argparse.ArgumentParser(description="GET one path and show what came back.")
    parser.add_argument("path", help="for example api/v1/health/ready")
    parser.add_argument("--request-id", help="send this X-Request-ID")
    parser.add_argument("--grep", help="print only the body lines that contain this text")
    options = parser.parse_args()
    headers = {"X-Request-ID": options.request_id} if options.request_id else {}
    response = httpx.get(
        f"{BASE_URL}/{options.path.lstrip('/')}", headers=headers, timeout=10, trust_env=False
    )
    print(response.status_code, response.reason_phrase)
    for name in SHOWN:
        if name in response.headers:
            print(f"{name}: {response.headers[name]}")
    lines = response.text.splitlines()
    print("\n".join(line for line in lines if options.grep is None or options.grep in line))


if __name__ == "__main__":
    main()
