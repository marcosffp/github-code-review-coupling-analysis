"""Porta de entrada das análises v1.3: as tabelas ``_v13`` lidas de uma vez."""

from typing import Protocol

from revarq.domain.models.study_v13_input import StudyV13Input

__all__ = ["StudyV13Source"]


class StudyV13Source(Protocol):
    def load(self) -> StudyV13Input:
        """Lê ``metricas_modulo_par``, ``metricas_repo_janela`` e ``metricas_confiabilidade_v13``.

        Tabela ausente ou vazia vem como tupla vazia, não como erro.
        """
        ...
