"""Unidades módulo x janela vistas pelos PRs: a base da confiabilidade do SAR."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from revarq.domain.models.language import Language
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord

__all__ = ["Unit", "units_of"]


@dataclass(frozen=True, slots=True)
class Unit:
    """Os SAR principais dos PRs que tocaram um módulo numa janela fixa."""

    repo_id: str
    module: str
    window: int
    language: Language
    sars: tuple[float, ...]


def units_of(
    pairs: Iterable[tuple[PullRequestSarRecord, PullRequestEdgeRecord]],
) -> list[Unit]:
    """Agrupa os PRs por (repositório, módulo tocado, janela fixa), como ``metricas_modulo_janela``.

    ``pairs`` traz cada PR da população com a sua linha ``ok`` de ``pr_arestas``; um PR que
    tocou vários módulos entra em várias unidades. Ordem por repositório, módulo e janela.
    """
    members: dict[tuple[str, str, int], list[float]] = defaultdict(list)
    language: dict[tuple[str, str, int], Language] = {}
    for pr, edge in pairs:
        for module in edge.touched_modules:
            key = (pr.repo_id.value, module, pr.fixed_window)
            members[key].append(pr.review_activity_score)
            language[key] = pr.language
    return [
        Unit(repo, module, window, language[(repo, module, window)], tuple(members[key]))
        for key in sorted(members)
        for repo, module, window in [key]
    ]
