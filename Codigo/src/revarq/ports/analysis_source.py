"""Porta de entrada das análises: os dados consolidados lidos de uma vez."""

from typing import Protocol

from revarq.domain.models.analysis_input import AnalysisInput

__all__ = ["AnalysisSource"]


class AnalysisSource(Protocol):
    def load(self) -> AnalysisInput:
        """Lê métricas, PRs e linguagens dos repositórios titulares.

        Levanta ``ContractViolation`` quando falta algum dos arquivos de entrada.
        """
        ...
