"""Unidades módulo x janela vistas pelos PRs: a base da confiabilidade do SAR."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from revarq.domain.models.language import Language
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.domain.models.study_analysis_input import StudyAnalysisInput

__all__ = ["Unit", "population_pairs", "units_of"]


@dataclass(frozen=True, slots=True)
class Unit:
    """Os SAR principais dos PRs que tocaram um módulo numa janela fixa."""

    repo_id: str
    module: str
    window: int
    language: Language
    sars: tuple[float, ...]


def population_pairs(
    data: StudyAnalysisInput,
) -> list[tuple[PullRequestSarRecord, PullRequestEdgeRecord]]:
    """Os PRs da população com a sua linha ``ok`` de ``pr_arestas``; vazio se faltar um dos dois."""
    edges = {
        (edge.repo_id.value, edge.pr_id): edge
        for edge in data.pr_edges
        if edge.status is PrEdgeStatus.OK
    }
    return [
        (row, edges[(row.repo_id.value, row.pr_id)])
        for row in data.pull_requests
        if (row.repo_id.value, row.pr_id) in edges
    ]


def units_of(
    pairs: Iterable[tuple[PullRequestSarRecord, PullRequestEdgeRecord]],
) -> list[Unit]:
    """Agrupa os PRs por (repositório, módulo tocado, janela fixa), como ``metricas_modulo_janela``.

    ``pairs`` traz cada PR da população com a sua linha ``ok`` de ``pr_arestas``; um PR que
    tocou vários módulos entra em várias unidades. Ordem por repositório, módulo e janela, e os
    PRs de cada unidade por número (a entrada em qualquer ordem dá o mesmo resultado).
    """
    members: dict[tuple[str, str, int], list[float]] = defaultdict(list)
    language: dict[tuple[str, str, int], Language] = {}
    for pr, edge in sorted(pairs, key=lambda pair: (pair[0].repo_id.value, pair[0].pr_id)):
        for module in edge.touched_modules:
            key = (pr.repo_id.value, module, pr.fixed_window)
            members[key].append(pr.review_activity_score)
            language[key] = pr.language
    return [
        Unit(repo, module, window, language[(repo, module, window)], tuple(members[key]))
        for key in sorted(members)
        for repo, module, window in [key]
    ]
