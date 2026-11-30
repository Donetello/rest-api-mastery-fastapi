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


# ---- the finished front page (task 22) ----

WALKTHROUGH = REPO / "docs" / "client-walkthrough.md"
DECISIONS = REPO / "docs" / "decisions.md"
LAB_20_PATH = "labs/lab-20-complete-and-validate"


def broken_relative_links(markdown_file):
    """Relative link targets in a Markdown file that do not exist, resolved from that file's folder."""
    text = markdown_file.read_text(encoding="utf-8")
    targets = [t.split("#")[0] for t in LINK.findall(text) if not re.match(r"^[a-z]+:|^#", t)]
    return [t for t in targets if t and not (markdown_file.parent / t).exists()]


def test_course_map_has_20_rows_each_linking_lab_and_runsheet():
    rows = {}
    for line in README.read_text(encoding="utf-8").splitlines():
        if match := MAP_ROW.match(line):
            rows[int(match.group(1))] = line
    assert sorted(rows) == list(range(1, 21))
    for number, row in rows.items():
        assert f"({lab_dir(number).relative_to(REPO).as_posix()})" in row, number
        assert f"(instructor/lesson-{number:02d}.md)" in row, number


def test_front_page_shows_one_command_start_for_lab_20():
    text = README.read_text(encoding="utf-8")
    assert "docker compose up -d --build --wait" in text
    assert f"cd {LAB_20_PATH}" in text
    assert lab_dir(20).relative_to(REPO).as_posix() == LAB_20_PATH


def test_front_page_mentions_seed_login_and_docs_url():
    text = README.read_text(encoding="utf-8")
    assert "alice@example.com" in text
    assert "Password123!" in text
    assert "http://127.0.0.1:8000/docs" in text


def test_front_page_has_the_sections_a_client_looks_for():
    text = README.read_text(encoding="utf-8")
    for needle in ("Starter files", "docs/decisions.md", "docs/client-walkthrough.md", "## Not included"):
        assert needle in text, needle


def test_decisions_doc_lists_all_15_choices_with_pick():
    rows = [
        line
        for line in DECISIONS.read_text(encoding="utf-8").splitlines()
        if line.startswith("| ") and not line.startswith("| Choice") and not line.startswith("|---")
    ]
    assert len(rows) == 15
    for row in rows:
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        assert len(cells) == 4, row  # choice, variants, pick, what happened during the build
        assert re.search(r"\*\*\([a-c]\)\*\*", cells[2]), row
        assert "(a)" in cells[1] and "(b)" in cells[1], row
        assert len(cells[3]) > 20, row
    assert "What changed during the build" in DECISIONS.read_text(encoding="utf-8")


def test_walkthrough_exists_and_links_resolve(tmp_path):
    text = WALKTHROUGH.read_text(encoding="utf-8")
    assert len(LINK.findall(text)) >= 6
    assert broken_relative_links(WALKTHROUGH) == []
    assert len(re.findall(r"^## Part \d", text, flags=re.MULTILINE)) == 6
    for needle in ("lesson-11.md", "lab-11", "lab-12", "docs/decisions.md", "alice@example.com"):
        assert needle in text, needle


def test_link_checker_really_flags_a_missing_relative_link(tmp_path):
    page = tmp_path / "page.md"
    (tmp_path / "there.md").write_text("x", encoding="utf-8")
    page.write_text("[ok](there.md) [bad](nowhere.md#top) [web](https://example.com/x)", encoding="utf-8")
    assert broken_relative_links(page) == ["nowhere.md"]
