"""Each lab fits the live-typing budget, and the previous lab plus this lab's starter/ still starts."""

import subprocess
import sys

import httpx
import pytest

from harness import REPO, existing_labs, lab_dir, load_check_config, running_lab


@pytest.mark.parametrize("n", [n for n in existing_labs() if n >= 4])
def test_lab_fits_typing_budget(n):
    result = subprocess.run(
        [sys.executable, str(REPO / "tools" / "typed_lines.py"), str(n)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("n", [n for n in existing_labs() if (lab_dir(n) / "starter").is_dir()])
def test_previous_lab_plus_starter_still_starts(n):
    with running_lab(n - 1, overlay_starter_of=n) as url:
        health = load_check_config(lab_dir(n - 1))["health"]
        assert httpx.get(url + health, timeout=10, trust_env=False).status_code == 200
