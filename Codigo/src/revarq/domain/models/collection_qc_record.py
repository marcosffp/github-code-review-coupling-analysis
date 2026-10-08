"""Linha de ``logs/qc_coleta_Pn.csv``: o controle de qualidade da coleta de um repositório."""

from dataclasses import dataclass, replace

from revarq.domain.models.invariants import require_non_negative
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.search_totals import SearchTotals

__all__ = ["SEARCH_CAP", "CollectionQcRecord"]

SEARCH_CAP = 1000
"""Teto de resultados que o GitHub devolve por busca."""


@dataclass(frozen=True, slots=True)
class CollectionQcRecord:
    """Protocolo 7.12: a soma das buscas tem de bater com o armazenamento, sem busca no teto.

    ``search_sum`` é ``None`` quando a coleta não registrou as buscas (a fonte não informa).
    O controle passa (``ok``) só se o armazenamento tem exatamente os PRs que as buscas
    acharam (``search_sum - edge_overlaps``), nenhuma busca chegou ao teto e nenhum PR está
    marcado como truncado. ``anomalous_prs`` explica uma diferença, mas não decide ``ok``.
    """

    repo_id: RepoId
    stored_prs: int
    search_sum: int | None
    edge_overlaps: int
    searches_at_cap: int
    truncated_prs: int
    anomalous_prs: int

    def __post_init__(self) -> None:
        require_non_negative(self.stored_prs, "stored_prs")
        if self.search_sum is not None:
            require_non_negative(self.search_sum, "search_sum")
        require_non_negative(self.edge_overlaps, "edge_overlaps")
        require_non_negative(self.searches_at_cap, "searches_at_cap")
        require_non_negative(self.truncated_prs, "truncated_prs")
        require_non_negative(self.anomalous_prs, "anomalous_prs")

    @classmethod
    def from_totals(
        cls, repo_id: RepoId, stored_prs: int, truncated_prs: int, totals: SearchTotals | None
    ) -> "CollectionQcRecord":
        if totals is None:
            return cls(repo_id, stored_prs, None, 0, 0, truncated_prs, 0)
        return cls(
            repo_id,
            stored_prs,
            totals.issue_count_sum,
            totals.edge_overlaps,
            totals.searches_at_cap,
            truncated_prs,
            totals.anomalous_prs,
        )

    @property
    def ok(self) -> bool:
        return not self.problems()

    def problems(self) -> list[str]:
        """Por que o controle não passa; lista vazia quando passa."""
        problems = []
        if self.search_sum is None:
            problems.append("the collection did not record its searches")
        elif self.stored_prs != self.search_sum - self.edge_overlaps:
            problems.append(
                f"storage has {self.stored_prs} pull request(s) "
                f"but the searches found {self.search_sum - self.edge_overlaps}"
            )
        if self.searches_at_cap:
            problems.append(
                f"{self.searches_at_cap} search(es) reached the {SEARCH_CAP} result cap"
            )
        if self.truncated_prs:
            problems.append(f"{self.truncated_prs} pull request(s) are marked truncated")
        return problems

    def with_storage(self, stored_prs: int, truncated_prs: int) -> "CollectionQcRecord":
        """Mesmos fatos das buscas, com a contagem do armazenamento relida."""
        return replace(self, stored_prs=stored_prs, truncated_prs=truncated_prs)
