"""Repository-wide hygiene: no secrets tracked, container files keep LF, labs ship .env.example."""

import subprocess
from pathlib import PurePosixPath

from harness import REPO, existing_labs, lab_dir

CONTAINER_SUFFIXES = (".sh", ".yaml", ".yml")


def tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True
    )
    return result.stdout.splitlines()


def test_no_env_file_is_tracked():
    env_files = [path for path in tracked_files() if PurePosixPath(path).name == ".env"]
    assert env_files == []


def test_container_files_use_lf():
    container_files = [
        path
        for path in tracked_files()
        if path.endswith(CONTAINER_SUFFIXES) or PurePosixPath(path).name == "Dockerfile"
    ]
    with_crlf = [path for path in container_files if b"\r\n" in (REPO / path).read_bytes()]
    assert with_crlf == []


def test_every_lab_has_env_example_or_is_design_lab():
    missing = [n for n in existing_labs() if n >= 4 and not (lab_dir(n) / ".env.example").is_file()]
    assert missing == []
