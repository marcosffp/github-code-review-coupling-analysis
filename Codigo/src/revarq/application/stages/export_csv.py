"""Etapa de exportação: grava os dados coletados como arquivos CSV em ``exportacao/``."""

from collections.abc import Sequence

from revarq.application.unit_of_work import RunSummary
from revarq.domain.errors import ConfigurationError, RevarqError
from revarq.ports.csv_export import ExportFile
from revarq.ports.run_logger import RunLogger

__all__ = ["ExportCsv"]


class ExportCsv:
    """Exporta cada arquivo na ordem dada e resume o resultado.

    Cada arquivo é uma unidade: se um falha por erro do pipeline (por exemplo um arquivo de origem
    com o cabeçalho trocado), a falha entra no resumo, vai para o log e os demais continuam. Um
    erro inesperado aborta a etapa. Exportar não tem checkpoint: o resultado é determinístico e
    cada arquivo é gravado por inteiro, de forma atômica, então rodar de novo é seguro.

    ``notice`` é um aviso para o usuário (por exemplo, "os dados já são CSV").
    """

    def __init__(self, files: Sequence[ExportFile], logger: RunLogger, notice: str | None) -> None:
        self._files = tuple(files)
        self._logger = logger
        self.notice = notice

    def run(self, only: frozenset[str]) -> RunSummary:
        """Exporta os arquivos dos esquemas em ``only`` (todos, se vazio).

        Um nome de esquema desconhecido é ``ConfigurationError``, antes de gravar qualquer coisa.
        """
        self._require_known(only)
        completed: list[str] = []
        skipped: list[str] = []
        failed: list[str] = []
        for file in self._files:
            if only and file.schema not in only:
                continue
            self._export(file, completed, skipped, failed)
        return RunSummary(tuple(completed), tuple(skipped), tuple(failed))

    def _export(
        self, file: ExportFile, completed: list[str], skipped: list[str], failed: list[str]
    ) -> None:
        try:
            rows = file.write()
        except RevarqError as error:
            reason = " ".join(str(error).split())
            self._logger.failure(file.name, reason)
            failed.append(f"{file.name}: {reason}")
            return
        if rows is None:
            skipped.append(file.name)
            return
        self._logger.info(f"exported {file.name}: {rows} rows")
        completed.append(file.name)

    def _require_known(self, only: frozenset[str]) -> None:
        known = sorted({file.schema for file in self._files})
        for name in sorted(only):
            if name not in known:
                raise ConfigurationError(f"unknown schema {name!r}; available: {', '.join(known)}")
