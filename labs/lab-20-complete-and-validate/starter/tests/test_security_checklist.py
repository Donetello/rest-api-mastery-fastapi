"""SECURITY-CHECKLIST.md is a promise: each OWASP API risk names code and a test that exist."""

import re
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
CHECKLIST = LAB / "SECURITY-CHECKLIST.md"
ROW = re.compile(r"^\|\s*(API\d+):2023")
RISKS = [f"API{n}" for n in range(1, 11)]  # OWASP API Security Top 10, 2023 edition


def rows() -> list[list[str]]:
    """Each risk row as its cells: risk, status, code, test, how it is closed."""
    lines = CHECKLIST.read_text(encoding="utf-8").splitlines()
    return [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in lines
        if ROW.match(line)
    ]


def names_in(cell: str) -> list[str]:
    return re.findall(r"`([^`]+)`", cell)


def test_all_ten_risks_are_listed_once_in_order():
    assert [row[0].split(":")[0] for row in rows()] == RISKS


def test_every_row_is_done_or_not_applicable():
    assert {
        row[0]: row[1] for row in rows() if row[1].lower() not in {"done", "not applicable"}
    } == {}


def test_every_row_names_code_that_exists():
    missing = {
        row[0]: path for row in rows() for path in names_in(row[2]) if not (LAB / path).is_file()
    }
    assert missing == {}
    assert [row[0] for row in rows() if not names_in(row[2])] == []


def test_every_row_names_a_test_that_exists():
    missing = []
    for row in rows():
        assert names_in(row[3]), f"{row[0]} names no test"
        for test_id in names_in(row[3]):
            path, _, name = test_id.partition("::")
            source = (LAB / path).read_text(encoding="utf-8") if (LAB / path).is_file() else ""
            if not re.search(rf"^\s*(async )?def {re.escape(name)}\(", source, re.MULTILINE):
                missing.append(test_id)
    assert missing == []
