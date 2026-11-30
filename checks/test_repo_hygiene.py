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


def test_default_hosts_in_settings_are_127_0_0_1_not_localhost():
    """Windows tries ::1 first for `localhost`; every new connection then waits about two seconds."""
    offenders = []
    for n in existing_labs():
        config = lab_dir(n) / "app" / "config.py"
        if n < 7 or not config.is_file():
            continue
        for number, line in enumerate(config.read_text(encoding="utf-8").splitlines(), 1):
            if "localhost" in line and not line.lstrip().startswith("#"):
                offenders.append(f"{config.relative_to(REPO).as_posix()}:{number}")
    assert offenders == []
