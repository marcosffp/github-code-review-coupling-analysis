from collections.abc import Mapping, Sequence
from pathlib import Path

from revarq.ports.command_runner import CommandResult, CommandRunner


class _EchoRunner:
    def run(
        self,
        args: Sequence[str],
        cwd: Path,
        timeout_seconds: float,
        env: Mapping[str, str] | None = None,
    ) -> CommandResult:
        return CommandResult(stdout=" ".join(args), stderr=str(cwd))


def test_structural_implementation_satisfies_port() -> None:
    runner: CommandRunner = _EchoRunner()

    result = runner.run(["git", "status"], Path("/repo"), 5.0)

    assert result == CommandResult(stdout="git status", stderr="/repo")
