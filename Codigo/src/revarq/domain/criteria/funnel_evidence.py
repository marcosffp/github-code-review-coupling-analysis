"""Evidências do funil de um candidato, obtidas sob demanda pelos critérios do protocolo.

Do mais barato ao mais caro: metadados, contagem da janela, PRs, commits, estrutura."""

from datetime import datetime
from typing import Protocol

from revarq.domain.criteria.funnel_measures import PrMeasures
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.structure_measures import StructureAssessment

__all__ = ["FunnelEvidence"]


class FunnelEvidence(Protocol):
    """Cada método pode custar chamadas à API e deve ser memoizado pela implementação."""

    def metadata(self) -> RepositoryMetadata: ...

    def now(self) -> datetime: ...

    def is_excluded(self) -> bool:
        """Verdadeiro se o repositório está na lista dos já usados (por exemplo, o piloto)."""
        ...

    def window_pr_count(self) -> int:
        """PRs integrados na janela de estudo, por uma contagem barata."""
        ...

    def pr_measures(self) -> PrMeasures:
        """As contagens do funil que saem dos PRs da janela: baixa os PRs (custo alto)."""
        ...

    def commit_counts(self) -> CommitCounts:
        """Os commits da janela, com os sem PR: a varredura mais cara depois da estrutura."""
        ...

    def structure(self) -> StructureAssessment:
        """Estrutura de módulos e extratibilidade (5.5 e 5.6): clona e extrai, o custo mais alto."""
        ...
