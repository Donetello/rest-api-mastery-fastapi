"""validate: the exit code, and the stack is removed however the stages end."""

import pytest

from scripts.validate import Stage, validate
from tests.unit.fake_stages import crashing, failing, interrupted, passing


def test_the_exit_code_is_zero_only_when_every_stage_and_the_tear_down_pass():
    assert validate([Stage("a", passing)], Stage("tear down", passing)) == 0
    assert validate([Stage("a", failing)], Stage("tear down", passing)) == 1
    assert validate([Stage("a", passing)], Stage("tear down", failing)) == 1


@pytest.mark.parametrize("work", [passing, failing, crashing, interrupted])
def test_the_stack_is_removed_however_the_stages_end(work, capsys: pytest.CaptureFixture[str]):
    removed: list[str] = []
    validate([Stage("a", work)], Stage("tear down", lambda: removed.append("yes")))
    assert removed == ["yes"]
    assert "PASS  tear down" in capsys.readouterr().out


def test_ctrl_c_stops_the_remaining_stages_and_exits_130():
    ran: list[str] = []
    stages = [Stage("slow", interrupted), Stage("never", lambda: ran.append("never"))]
    assert validate(stages, Stage("tear down", passing)) == 130
    assert ran == []
