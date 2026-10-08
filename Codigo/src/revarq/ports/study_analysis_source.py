"""Porta de entrada das análises do protocolo: as tabelas novas lidas de uma vez."""

from typing import Protocol

from revarq.domain.models.study_analysis_input import StudyAnalysisInput

__all__ = ["StudyAnalysisSource"]


class StudyAnalysisSource(Protocol):
    def load(self) -> StudyAnalysisInput:
        """Lê ``metricas_pr_sar``, ``pr_arestas`` e ``metricas_modulo_janela``.

        Tabela ausente ou vazia vem como tupla vazia, não como erro: cada análise exige as que
        usa e falha sozinha.
        """
        ...
