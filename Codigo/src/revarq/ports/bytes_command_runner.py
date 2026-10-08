"""Porta de execução de comandos externos que leem e escrevem bytes (``git cat-file --batch``)."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol

__all__ = ["BytesCommandRunner"]


class BytesCommandRunner(Protocol):
    def run(
        self,
        args: Sequence[str],
        cwd: Path,
        timeout_seconds: float,
        stdin: bytes,
        env: Mapping[str, str] | None = None,
    ) -> bytes:
        """Executa o comando em ``cwd`` com ``stdin`` na entrada e devolve a saída padrão crua.

        Código de saída diferente de 0 ou estouro do timeout levantam ``PermanentError``;
        executável ausente levanta ``ConfigurationError``.
        """
        ...
