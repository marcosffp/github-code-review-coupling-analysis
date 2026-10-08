"""Porta do ``modules.json`` de um repositório (protocolo 6.1, versionável)."""

from typing import Protocol

from revarq.domain.models.language import Language
from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.models.module_summary_record import ModuleSummaryRecord

__all__ = ["ModulesFileStore"]


class ModulesFileStore(Protocol):
    def write(
        self,
        language: Language,
        modules: tuple[ModuleRecord, ...],
        summary: ModuleSummaryRecord,
    ) -> None:
        """Grava, de forma atômica, o layout congelado do repositório de ``summary``.

        O conteúdo é determinístico: as mesmas entradas geram os mesmos bytes.
        """
        ...
