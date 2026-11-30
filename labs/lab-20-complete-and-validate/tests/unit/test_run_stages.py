"""run_stages: one line per stage, and a failing or crashing stage stops no other."""

import pytest

from scripts.validate import Stage, run_stages
from tests.unit.fake_stages import crashing, failing, interrupted, passing, result_lines


def test_every_stage_gets_one_line_and_a_failure_does_not_stop_the_next(
    capsys: pytest.CaptureFixture[str],
):
    stages = [Stage("one", passing), Stage("two", failing), Stage("three", passing)]
    failed = run_stages(stages)
    lines = result_lines(capsys.readouterr().out)
    assert [line.split("  ")[:2] for line in lines] == [
        ["PASS", "one"],
        ["FAIL", "two"],
        ["PASS", "three"],
    ]
    assert failed == ["two"]


def test_a_line_ends_with_the_seconds_the_stage_took(capsys: pytest.CaptureFixture[str]):
    run_stages([Stage("one", passing)])
    assert result_lines(capsys.readouterr().out)[0].endswith("s)")


def test_the_reason_follows_the_fail_line_and_is_never_mistaken_for_a_result(
    capsys: pytest.CaptureFixture[str],
):
    run_stages([Stage("two", failing)])
    output = capsys.readouterr().out.splitlines()
    assert output[0].startswith("FAIL  two")
    assert output[1] == "      the reason, in words"
    assert len(result_lines("\n".join(output))) == 1


def test_a_crash_inside_a_stage_is_that_stages_failure_not_the_end_of_the_run(
    capsys: pytest.CaptureFixture[str],
):
    failed = run_stages([Stage("crash", crashing), Stage("after", passing)])
    output = capsys.readouterr().out
    assert failed == ["crash"]
    assert "ZeroDivisionError: division by zero" in output
    assert "PASS  after" in output


def test_ctrl_c_reports_the_stage_and_goes_on_up_to_the_caller(capsys: pytest.CaptureFixture[str]):
    ran: list[str] = []
    stages = [Stage("slow", interrupted), Stage("never", lambda: ran.append("never"))]
    with pytest.raises(KeyboardInterrupt):
        run_stages(stages)
    assert "FAIL  slow  (interrupted)" in capsys.readouterr().out
    assert ran == []
