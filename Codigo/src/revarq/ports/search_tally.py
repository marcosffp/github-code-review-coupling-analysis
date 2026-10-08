"""Porta onde a fonte de PRs registra o que as suas buscas informaram."""

from typing import Protocol

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.search_totals import SearchTotals

__all__ = ["SearchTally"]


class SearchTally(Protocol):
    """Contabilidade das buscas por repositório, lida pela etapa depois de ``merged_between``.

    A fonte chama ``begin`` no início de cada ``merged_between`` (zera o repositório) e depois
    registra cada busca e cada irregularidade. É seguro para várias threads, desde que cada
    repositório seja coletado por uma thread por vez (a unidade de trabalho é o repositório).
    """

    def begin(self, repo: RepoId) -> None:
        """Zera os totais do repositório: começa uma coleta."""
        ...

    def record_search(self, repo: RepoId, issue_count: int, *, at_cap: bool) -> None:
        """Registra uma busca: o ``issueCount`` dela e se chegou ao teto de resultados."""
        ...

    def record_edge_overlap(self, repo: RepoId) -> None:
        """Registra um PR visto numa borda de subintervalo (contado em duas buscas)."""
        ...

    def record_anomaly(self, repo: RepoId) -> None:
        """Registra um PR que a busca devolveu e a coleta descartou."""
        ...

    def totals(self, repo: RepoId) -> SearchTotals | None:
        """Os totais da última coleta do repositório, ou ``None`` se nenhuma foi registrada."""
        ...
