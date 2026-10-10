"""Porta da consulta que gera a lista de candidatos do protocolo (5.7, passo 1)."""

from typing import Protocol

from revarq.domain.models.candidate_list_entry import CandidateQuery
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

__all__ = ["CandidateSearch"]


class CandidateSearch(Protocol):
    def candidates(self, language: Language, query: CandidateQuery) -> tuple[RepoId, ...]:
        """Todos os repositórios da linguagem que cumprem ``query``, sem repetição.

        A busca não se limita a 1.000 resultados: o adaptador divide a consulta em faixas.
        A ordem é estável (por estrelas, decrescente, desempatando pelo identificador).
        """
        ...
