"""Start a new lab folder as a copy of an existing one.

Usage: python tools/new_lab.py <from_n> <to_folder_name>
Example: python tools/new_lab.py 4 lab-05-request-handling-async

Copies labs/lab-<from_n>-*/ to labs/<to_folder_name>/, skipping .venv, __pycache__ and starter.
"""

import re
import shutil
import sys
from pathlib import Path

LABS = Path(__file__).resolve().parent.parent / "labs"


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not argv[0].isdigit():
        print(__doc__)
        return 2
    from_n, to_name = int(argv[0]), argv[1]
    if not re.fullmatch(r"lab-\d\d-[a-z0-9-]+", to_name):
        print(f"folder name must look like lab-NN-short-topic, got {to_name!r}")
        return 2
    sources = [path for path in LABS.glob(f"lab-{from_n:02d}-*") if path.is_dir()]
    if not sources:
        print(f"no folder labs/lab-{from_n:02d}-*")
        return 2
    target = LABS / to_name
    if target.exists():
        print(f"{target} already exists")
        return 2
    shutil.copytree(sources[0], target, ignore=shutil.ignore_patterns(".venv", "__pycache__", "starter"))
    print(f"copied {sources[0].name} -> {to_name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
