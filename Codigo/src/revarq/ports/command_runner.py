"""Porta de execução de comandos externos com timeout."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

__all__ = ["CommandResult", "CommandRunner"]


@dataclass(frozen=True, slots=True)
class CommandResult:
    stdout: str
    stderr: str


class CommandRunner(Protocol):
    def run(
        self,
        args: Sequence[str],
        cwd: Path,
        timeout_seconds: float,
        env: Mapping[str, str] | None = None,
    ) -> CommandResult:
        """Executa o comando em ``cwd`` e devolve a saída padrão e o erro padrão.

        Código de saída diferente de 0 ou estouro do timeout levantam
        ``PermanentError``; executável ausente levanta ``ConfigurationError``.
        """
        ...
