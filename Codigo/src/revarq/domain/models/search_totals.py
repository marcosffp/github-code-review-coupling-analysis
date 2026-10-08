"""O que as buscas de PRs de um repositório informaram, para o controle de qualidade."""

from dataclasses import dataclass

from revarq.domain.models.invariants import require_non_negative

__all__ = ["SearchTotals"]


@dataclass(frozen=True, slots=True)
class SearchTotals:
    """Totais das buscas de uma coleta, somados sobre os subintervalos de busca.

    ``issue_count_sum`` é a soma do ``issueCount`` de cada subintervalo. Os subintervalos
    dividem o período e o qualificador ``merged:`` é inclusivo nas duas pontas, então um PR
    integrado exatamente numa borda é contado em dois subintervalos (ou, na borda inicial,
    entra na contagem e fica fora da janela ``(início, fim]``): ``edge_overlaps`` é o número
    dessas repetições, observadas nos próprios resultados. ``searches_at_cap`` conta as buscas
    cujo total chegou ao teto de 1000 resultados. ``anomalous_prs`` conta os PRs que a busca
    devolveu e a coleta descartou.

    O total não depende de ``known``: a retomada refaz as buscas e vê os mesmos subintervalos,
    então ``issue_count_sum - edge_overlaps`` continua comparável com todos os PRs gravados
    (os de antes e os novos).
    """

    issue_count_sum: int
    edge_overlaps: int
    searches_at_cap: int
    anomalous_prs: int

    def plus(self, other: "SearchTotals") -> "SearchTotals":
        """Soma dois totais: as buscas de intervalos diferentes da mesma coleta."""
        return SearchTotals(
            self.issue_count_sum + other.issue_count_sum,
            self.edge_overlaps + other.edge_overlaps,
            self.searches_at_cap + other.searches_at_cap,
            self.anomalous_prs + other.anomalous_prs,
        )

    def __post_init__(self) -> None:
        require_non_negative(self.issue_count_sum, "issue_count_sum")
        require_non_negative(self.edge_overlaps, "edge_overlaps")
        require_non_negative(self.searches_at_cap, "searches_at_cap")
        require_non_negative(self.anomalous_prs, "anomalous_prs")
