"""``metricas_modulo_janela``: o SAR encolhido e o crescimento de fronteira por módulo e janela."""

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.empirical_bayes import shrink
from revarq.domain.models.language import Language
from revarq.domain.models.module_window_record import ModuleWindowRecord
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord
from revarq.domain.models.repo_id import RepoId

__all__ = ["module_window_metrics"]

type _UnitKey = tuple[str, str, int]

_MISSING_LANGUAGE = "repository {repo} has no language in repos; run revarq-consolidate"


def module_window_metrics(
    sar_rows: Sequence[PullRequestSarRecord],
    pr_edges: Sequence[PullRequestEdgeRecord],
    module_windows: Sequence[ModuleWindowRecord],
    languages: Mapping[RepoId, Language],
) -> tuple[ModuleWindowSarRecord, ...]:
    """Uma linha por linha de ``modulo_janela``, ordenada por repositório, módulo e janela.

    Os PRs de cada unidade são os da população principal cujo ``pr_arestas`` é ``ok`` e cujos
    módulos tocados incluem o módulo, na janela fixa do PR. O encolhimento é ajustado sobre
    todas as unidades com PR, de todos os repositórios juntos (ver
    ``domain.metrics.empirical_bayes``). O corte do mínimo de PRs por unidade é da análise, não
    daqui: a tabela guarda ``n_prs``.
    """
    ordered = sorted(module_windows, key=_unit_key)
    members = _sar_by_unit(sar_rows, pr_edges)
    groups = [members.get(_unit_key(unit), []) for unit in ordered]
    result = shrink(groups)
    return tuple(
        _record(unit, group, estimate, languages)
        for unit, group, estimate in zip(ordered, groups, result.estimates, strict=True)
    )


def _unit_key(unit: ModuleWindowRecord) -> _UnitKey:
    return (unit.repo_id.value, unit.module, unit.window)


def _sar_by_unit(
    sar_rows: Sequence[PullRequestSarRecord], pr_edges: Sequence[PullRequestEdgeRecord]
) -> dict[_UnitKey, list[float]]:
    touched = {
        (edge.repo_id.value, edge.pr_id): edge.touched_modules
        for edge in pr_edges
        if edge.status is PrEdgeStatus.OK
    }
    members: dict[_UnitKey, list[float]] = defaultdict(list)
    for row in sar_rows:
        for module in touched.get((row.repo_id.value, row.pr_id), ()):
            members[(row.repo_id.value, module, row.fixed_window)].append(row.review_activity_score)
    return members


def _record(
    unit: ModuleWindowRecord,
    group: Sequence[float],
    estimate: float | None,
    languages: Mapping[RepoId, Language],
) -> ModuleWindowSarRecord:
    language = languages.get(unit.repo_id)
    if language is None:
        raise ContractViolation(_MISSING_LANGUAGE.format(repo=unit.repo_id))
    return ModuleWindowSarRecord(
        repo_id=unit.repo_id,
        module=unit.module,
        window=unit.window,
        language=language,
        prs_count=len(group),
        mean_sar=_unit_interval(math.fsum(group) / len(group)) if group else None,
        shrunk_sar=None if estimate is None else _unit_interval(estimate),
        boundary=unit.boundary,
        previous_boundary=unit.previous_boundary,
        relative_growth=unit.relative_growth,
        absolute_growth=unit.absolute_growth,
        growth_per_30_days=unit.growth_per_30_days,
    )


def _unit_interval(value: float) -> float:
    """Tira o erro de arredondamento de ponto flutuante que passa de 0 ou de 1."""
    return min(1.0, max(0.0, value))
