"""Linha de ``candidatos_lista_<data>.csv`` e a consulta que a produz."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_negative
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.timestamps import require_aware

__all__ = ["CandidateListEntry", "CandidateQuery", "candidate_entries"]


@dataclass(frozen=True, slots=True)
class CandidateListEntry:
    """Um candidato da lista de uma data, na ordem em que a consulta o devolveu."""

    repo_id: RepoId
    language: Language


@dataclass(frozen=True, slots=True)
class CandidateQuery:
    """Filtros da consulta à API (v1.3, seção 5): a linguagem principal e não fork são sempre
    aplicados; arquivado e template não filtram (F-02). ``min_stars`` e ``max_stars`` (opcional)
    delimitam a rodada, ``created_before`` limita as faixas de criação e ``pushed_after`` é o
    atalho de T5."""

    min_stars: int
    created_before: datetime
    pushed_after: datetime
    max_stars: int | None = None

    def __post_init__(self) -> None:
        require_non_negative(self.min_stars, "min_stars")
        if self.max_stars is not None and self.max_stars < self.min_stars:
            raise ContractViolation("max_stars must not be below min_stars")
        require_aware(self.created_before, "created_before")
        require_aware(self.pushed_after, "pushed_after")


def candidate_entries(language: Language, repos: tuple[RepoId, ...]) -> list[CandidateListEntry]:
    return [CandidateListEntry(repo, language) for repo in repos]
