from collections.abc import Sequence
from pathlib import Path

import pytest

from revarq.domain.errors import PermanentError
from revarq.ports.command_runner import CommandResult, CommandRunner
from tests.fakes.fake_command_runner import FakeCommandRunner

_CWD = Path("/work")


def test_returns_scripted_results_in_order() -> None:
    first = CommandResult("one", "")
    second = CommandResult("two", "warn")
    runner: CommandRunner = FakeCommandRunner([first, second])

    assert runner.run(["a"], _CWD, 1.0) == first
    assert runner.run(["b"], _CWD, 1.0) == second


def test_raises_scripted_exception() -> None:
    runner = FakeCommandRunner([PermanentError("boom")])

    with pytest.raises(PermanentError, match="boom"):
        runner.run(["a"], _CWD, 1.0)


def test_callable_item_receives_args_and_cwd() -> None:
    def write_output(args: Sequence[str], cwd: Path) -> CommandResult:
        return CommandResult(stdout=f"{'|'.join(args)}@{cwd}", stderr="")

    runner = FakeCommandRunner([write_output])

    assert runner.run(["x", "y"], _CWD, 1.0) == CommandResult("x|y@/work", "")


def test_records_calls() -> None:
    runner = FakeCommandRunner([CommandResult("", ""), CommandResult("", "")])

    runner.run(["a", "b"], _CWD, 2.5)
    runner.run(["c"], Path("/other"), 7.0, {"K": "V"})

    assert runner.calls == [
        (("a", "b"), _CWD, 2.5, None),
        (("c",), Path("/other"), 7.0, {"K": "V"}),
    ]


def test_exhausted_script_raises_assertion_error() -> None:
    runner = FakeCommandRunner([])

    with pytest.raises(AssertionError, match="script"):
        runner.run(["a"], _CWD, 1.0)


def test_failed_scripted_call_is_still_recorded() -> None:
    runner = FakeCommandRunner([PermanentError("boom")])

    with pytest.raises(PermanentError):
        runner.run(["a"], _CWD, 1.0)

    assert runner.calls == [(("a",), _CWD, 1.0, None)]


def test_assert_exhausted_passes_when_script_was_consumed() -> None:
    runner = FakeCommandRunner([CommandResult("", "")])
    runner.run(["a"], _CWD, 1.0)

    runner.assert_exhausted()


def test_assert_exhausted_fails_when_items_remain() -> None:
    runner = FakeCommandRunner([CommandResult("", ""), CommandResult("", "")])
    runner.run(["a"], _CWD, 1.0)

    with pytest.raises(AssertionError, match="1 unused"):
        runner.assert_exhausted()
