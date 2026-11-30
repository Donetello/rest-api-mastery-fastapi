"""Lab 15: the application has its own pytest suite (in-process, one rolled-back transaction per test, a
separate taskapi_test database) that passes in any order, leaves that database empty and covers >= 85%."""

import json
import re
import tomllib

import pytest

from harness import lab_dir, run_in_lab

LAB = 15
SEEDS = (11, 2026)  # two different shuffles of the same tests

# Runs inside a temporary copy of the lab, database up: the suite twice with a fixed shuffle each time,
# and the rows left in the application tables after each run.
SEEDS_SCRIPT = """
import asyncio, json, os, subprocess, sys
import asyncpg

TABLES = ["users", "tasks", "refresh_tokens", "task_exports"]

async def count_rows():
    connection = await asyncpg.connect(
        host="127.0.0.1", port=int(os.environ["DB_PORT"]), user="taskapi", password="taskapi",
        database="taskapi_test",
    )
    try:
        return {t: await connection.fetchval(f"SELECT count(*) FROM {t}") for t in TABLES}
    finally:
        await connection.close()

results = {}
for seed in __SEEDS__:
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "randomly", f"--randomly-seed={seed}"],
        capture_output=True, text=True,
    )
    results[str(seed)] = {"code": run.returncode, "tail": run.stdout[-1500:], "rows": asyncio.run(count_rows())}
print(json.dumps(results))
""".replace("__SEEDS__", repr(SEEDS))


@pytest.fixture(scope="module")
def seeded_runs() -> dict:
    result = run_in_lab(LAB, ["uv", "run", "python", "-c", SEEDS_SCRIPT])
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_lab_suite_passes():
    result = run_in_lab(LAB, ["uv", "run", "pytest", "-q"])
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-2000:]
    assert re.search(r"\d+ passed", result.stdout), result.stdout[-1000:]
    assert "Required test coverage of 85% reached" in result.stdout  # the threshold ran, and held


def test_coverage_threshold_is_configured_at_85():
    with open(lab_dir(LAB) / "pyproject.toml", "rb") as file:
        pyproject = tomllib.load(file)
    options = pyproject["tool"]["pytest"]["ini_options"]["addopts"].split()
    assert "--cov=app" in options and "--cov-fail-under=85" in options
    dev = " ".join(pyproject["dependency-groups"]["dev"])
    for package in ("pytest==", "pytest-asyncio==", "pytest-cov==", "pytest-randomly==", "httpx=="):
        assert package in dev, package


def test_suite_passes_in_random_order(seeded_runs):
    for seed, run in seeded_runs.items():
        assert run["code"] == 0, f"seed {seed}:\n{run['tail']}"
        assert "passed" in run["tail"], seed
    assert len(seeded_runs) == 2  # two different seeds, two runs


def test_suite_leaves_test_database_empty(seeded_runs):
    for seed, run in seeded_runs.items():
        assert run["rows"] == {"users": 0, "tasks": 0, "refresh_tokens": 0, "task_exports": 0}, seed
