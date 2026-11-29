"""Count the lines the instructor types live in one lab, against the budget of 160.

Usage: python tools/typed_lines.py <n>

Typed lines = non-blank lines in lab n that are not already in the start state, where the
start state is lab n-1 with lab n's starter/ files copied on top. Lines changed in a file
that exists in the start state count as typed; unchanged lines do not.

Not counted: uv.lock, requirements.txt, README.md, .env.example, *.json exports, lab.toml
(check configuration, never typed on camera), the files `alembic init` and `alembic revision`
generate (alembic.ini, migrations/script.py.mako, migrations/README, and everything in
migrations/versions/*.py outside the upgrade() and downgrade() bodies).

Exit code 1 if over budget, 2 if the lab does not exist.
"""

import difflib
import re
import sys
from pathlib import Path

LABS = Path(__file__).resolve().parent.parent / "labs"
BUDGET = 160
SKIPPED_DIRS = {".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "exports", "outbox"}
NOT_COUNTED = {"uv.lock", "requirements.txt", "README.md", ".env.example", ".env", "lab.toml",
               "alembic.ini", "migrations/script.py.mako", "migrations/README"}


def find_lab(n: int) -> Path | None:
    matches = [path for path in LABS.glob(f"lab-{n:02d}-*") if path.is_dir()]
    return matches[0] if matches else None


def read_tree(root: Path | None, skip_starter: bool) -> dict[str, list[str]]:
    """Map each text file's path (relative, with /) to its lines."""
    files: dict[str, list[str]] = {}
    if root is None or not root.is_dir():
        return files
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if not path.is_file() or SKIPPED_DIRS.intersection(relative.parts):
            continue
        if skip_starter and relative.parts[0] == "starter":
            continue
        try:
            files[relative.as_posix()] = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue  # binary file
    return files


def is_counted(relative: str) -> bool:
    return relative not in NOT_COUNTED and not relative.endswith(".json")


def migration_body(lines: list[str]) -> list[str]:
    """Keep only the hand-written part of a generated migration: upgrade()/downgrade() bodies."""
    kept = []
    inside = False
    for line in lines:
        if re.match(r"def (upgrade|downgrade)\(", line):
            inside = True
        elif line and not line[0].isspace():
            inside = False
        elif inside and not line.strip().startswith("# ###") and line.strip() != "pass":
            kept.append(line)
    return kept


def comparable(relative: str, lines: list[str]) -> list[str]:
    if re.fullmatch(r"migrations/versions/[^/]+\.py", relative):
        lines = migration_body(lines)
    return [line for line in lines if line.strip()]


def added_lines(before: list[str], after: list[str]) -> int:
    matcher = difflib.SequenceMatcher(a=before, b=after, autojunk=False)
    return sum(j2 - j1 for tag, _, _, j1, j2 in matcher.get_opcodes() if tag in ("replace", "insert"))


def typed_lines(n: int) -> dict[str, int]:
    """Return typed-line counts per file for lab n (files with zero are left out)."""
    lab = find_lab(n)
    if lab is None:
        raise LookupError(f"no folder labs/lab-{n:02d}-*")
    start = read_tree(find_lab(n - 1), skip_starter=True)
    start.update(read_tree(lab / "starter", skip_starter=False))
    counts = {}
    for relative, lines in sorted(read_tree(lab, skip_starter=True).items()):
        if not is_counted(relative):
            continue
        count = added_lines(comparable(relative, start.get(relative, [])), comparable(relative, lines))
        if count:
            counts[relative] = count
    return counts


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not argv[0].isdigit():
        print(__doc__)
        return 2
    n = int(argv[0])
    try:
        counts = typed_lines(n)
    except LookupError as error:
        print(error)
        return 2
    for relative, count in counts.items():
        print(f"{count:5d}  {relative}")
    total = sum(counts.values())
    print(f"lab {n:02d}: {total} typed lines (budget {BUDGET})")
    return 1 if total > BUDGET else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
