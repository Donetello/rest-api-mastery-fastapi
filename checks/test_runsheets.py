"""Instructor run-sheets: same eight sections, a start folder that exists, 25-35 minutes, starter files named."""

import re
from pathlib import Path

import pytest

from harness import REPO, existing_labs, lab_dir

INSTRUCTOR = REPO / "instructor"
HEADINGS = ["Outcome", "Before recording", "Opening", "Concepts", "Lab walkthrough",
            "Break it on purpose", "Recap and next lesson", "Timing"]
TIMING_LINE = re.compile(r"^- (.+): (\d+) min$")
LAB_PATH = re.compile(r"labs/lab-\d\d-[a-z0-9-]+")

RUNSHEETS = sorted(INSTRUCTOR.glob("lesson-*.md"))


def lesson_number(runsheet: Path) -> int:
    return int(runsheet.stem.removeprefix("lesson-"))


def headings(text: str) -> list[str]:
    found = []
    in_code = False
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        elif not in_code and line.startswith("## "):
            found.append(line[3:].strip())
    return found


def section(text: str, heading: str) -> str:
    """Return the body of the `## heading` section, up to the next `## ` heading."""
    match = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    assert match, f"no '## {heading}' section"
    return match.group(1)


@pytest.mark.parametrize("runsheet", [INSTRUCTOR / "_template.md", *RUNSHEETS], ids=lambda p: p.name)
def test_each_runsheet_has_the_eight_sections_in_order(runsheet):
    assert headings(runsheet.read_text(encoding="utf-8")) == HEADINGS


@pytest.mark.parametrize("n", existing_labs())
def test_each_existing_lab_has_a_runsheet(n):
    assert (INSTRUCTOR / f"lesson-{n:02d}.md").is_file()


@pytest.mark.parametrize("runsheet", [r for r in RUNSHEETS if lesson_number(r) >= 5], ids=lambda p: p.name)
def test_runsheet_names_an_existing_start_folder(runsheet):
    before = section(runsheet.read_text(encoding="utf-8"), "Before recording")
    folders = LAB_PATH.findall(before)
    assert folders, "'Before recording' names no labs/ folder"
    assert all((REPO / folder).is_dir() for folder in folders), folders


@pytest.mark.parametrize("runsheet", RUNSHEETS, ids=lambda p: p.name)
def test_timing_totals_between_25_and_35_minutes(runsheet):
    timing = section(runsheet.read_text(encoding="utf-8"), "Timing")
    minutes = [int(m.group(2)) for line in timing.splitlines() if (m := TIMING_LINE.match(line.strip()))]
    assert minutes, "no '- <name>: <int> min' lines in Timing"
    assert 25 <= sum(minutes) <= 35


@pytest.mark.parametrize(
    "n", [n for n in existing_labs() if (lab_dir(n) / "starter").is_dir()]
)
def test_runsheet_names_every_starter_file(n):
    starter = lab_dir(n) / "starter"
    text = (INSTRUCTOR / f"lesson-{n:02d}.md").read_text(encoding="utf-8")
    files = [p.relative_to(starter).as_posix() for p in starter.rglob("*") if p.is_file()]
    assert [f for f in files if f not in text] == []
