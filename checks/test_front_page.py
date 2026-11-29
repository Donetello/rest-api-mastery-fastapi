"""The client-facing README: links resolve and the course map lists every lab that exists."""

import re

from harness import REPO, existing_labs, lab_dir

README = REPO / "README.md"
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)[^)]*\)")
MAP_ROW = re.compile(r"^\|\s*(\d+)\s*\|")


def test_course_map_links_resolve():
    targets = LINK.findall(README.read_text(encoding="utf-8"))
    relative = [t.split("#")[0] for t in targets if not re.match(r"^[a-z]+:|^#", t)]
    missing = [t for t in relative if not (REPO / t).exists()]
    assert missing == []


def test_course_map_has_a_row_per_existing_lab():
    rows = {}
    for line in README.read_text(encoding="utf-8").splitlines():
        if match := MAP_ROW.match(line):
            rows[int(match.group(1))] = line
    missing = [n for n in existing_labs() if n not in rows or lab_dir(n).name not in rows[n]]
    assert missing == []
