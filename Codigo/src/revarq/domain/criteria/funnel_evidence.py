"""Evidências do funil de um candidato, obtidas sob demanda pelos critérios do protocolo."""

from datetime import datetime
from typing import Protocol

from revarq.domain.criteria.funnel_measures import FunnelMeasures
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

    def measures(self) -> FunnelMeasures:
        """As contagens do funil, a partir dos PRs e commits da janela (custo alto)."""
        ...

    def structure(self) -> StructureAssessment:
        """Estrutura de módulos e extratibilidade (5.5 e 5.6): clona e extrai, o custo mais alto."""
        ...
