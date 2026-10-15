"""Porta da pré-carga em lote dos metadados e da contagem da janela de vários candidatos."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata

__all__ = ["CandidatePrefetch", "PrefetchedCandidate"]


@dataclass(frozen=True, slots=True)
class PrefetchedCandidate:
    """O que o lote trouxe de um candidato; ``error`` é o que a chamada individual levantaria.

    Um erro isolado (repositório sumido, repositório vazio) fica aqui e é levantado só quando
    um critério pede o dado, como na chamada individual. ``window_pr_count`` é ``None`` se o
    lote não o buscou (por exemplo, porque o metadado já falhou).
    """

    metadata: RepositoryMetadata | None = None
    window_pr_count: int | None = None
    error: Exception | None = None


class CandidatePrefetch(Protocol):
    def prefetch(self, repos: Sequence[RepoId]) -> Mapping[RepoId, PrefetchedCandidate]:
        """Metadados e contagem de PRs integrados na janela de estudo, em poucas consultas."""
        ...
