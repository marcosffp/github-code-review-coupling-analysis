"""Executor de comandos roteirizado para os testes dos adapters de processo."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path

from revarq.ports.command_runner import CommandResult

__all__ = ["FakeCommandRunner", "ScriptItem"]

ScriptItem = CommandResult | Exception | Callable[[Sequence[str], Path], CommandResult]


class FakeCommandRunner:
    def __init__(self, results: Iterable[ScriptItem]) -> None:
        self._script = list(results)
        self._position = 0
        self.calls: list[tuple[tuple[str, ...], Path, float, Mapping[str, str] | None]] = []

    def run(
        self,
        args: Sequence[str],
        cwd: Path,
        timeout_seconds: float,
        env: Mapping[str, str] | None = None,
    ) -> CommandResult:
        self.calls.append((tuple(args), cwd, timeout_seconds, env))
        item = self._next_item()
        if isinstance(item, Exception):
            raise item
        if isinstance(item, CommandResult):
            return item
        return item(args, cwd)

    def assert_exhausted(self) -> None:
        unused = len(self._script) - self._position
        if unused:
            raise AssertionError(f"command runner script has {unused} unused items")

    def _next_item(self) -> ScriptItem:
        if self._position >= len(self._script):
            raise AssertionError("command runner script exhausted")
        item = self._script[self._position]
        self._position += 1
        return item
