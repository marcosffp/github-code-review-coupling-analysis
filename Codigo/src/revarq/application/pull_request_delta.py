"""ΔI de um PR: variação da instabilidade média dos módulos tocados."""

from collections.abc import Sequence

from revarq.domain.metrics.coupling_aggregator import aggregate_coupling
from revarq.domain.metrics.delta_metrics import delta_i, delta_relative
from revarq.domain.metrics.statistics import mean_or_none
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.file_edge import FileEdge
from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.pull_request_record import PullRequestRecord

__all__ = ["missing_modules", "pull_request_delta", "touched_instability"]


def pull_request_delta(
    pr: PullRequestRecord,
    edges_pre: Sequence[FileEdge],
    edges_pos: Sequence[FileEdge],
    layout_pre: ModuleLayout,
    layout_pos: ModuleLayout,
) -> DeltaRecord:
    """Calcula ΔI agregando o acoplamento antes e depois do PR.

    Segue a regra literal do plano piloto: cada lado tem a sua média (``asi``) de I
    sobre os módulos tocados que existem no layout daquele lado e têm I definido.
    Por isso as duas médias podem ter populações diferentes. O caso típico é um módulo
    que o PR cria ou renomeia: ele só entra na média do lado em que existe, e ΔI
    mistura a mudança de acoplamento com a mudança do conjunto de módulos. Se algum
    lado fica sem nenhum módulo com I, o resultado tem ``status=falha`` e os campos vazios.
    """
    asi_pre = touched_instability(pr, edges_pre, layout_pre)
    asi_pos = touched_instability(pr, edges_pos, layout_pos)
    if asi_pre is None or asi_pos is None:
        return _failure(pr)
    delta = delta_i(asi_pre, asi_pos)
    return DeltaRecord(
        pr.repo_id,
        pr.pr_id,
        pr.parent_sha,
        pr.merge_commit_sha,
        CalculationStatus.OK,
        asi_pre,
        asi_pos,
        delta,
        delta_relative(delta, pr.touched_module_count),
    )


def touched_instability(
    pr: PullRequestRecord, edges: Sequence[FileEdge], layout: ModuleLayout
) -> float | None:
    """Média de I dos módulos tocados que têm I definido; ``None`` se nenhum tem."""
    pairs = [(edge.source, edge.target) for edge in edges]
    coupling = aggregate_coupling(pairs, layout)
    values = (coupling[module].instability for module in pr.touched_modules if module in coupling)
    return mean_or_none(values)


def missing_modules(pr: PullRequestRecord, layout: ModuleLayout) -> tuple[str, ...]:
    """Módulos tocados pelo PR que o layout não tem, na ordem de ``touched_modules``."""
    known = set(layout.modules)
    return tuple(module for module in pr.touched_modules if module not in known)


def _failure(pr: PullRequestRecord) -> DeltaRecord:
    return DeltaRecord(
        pr.repo_id, pr.pr_id, pr.parent_sha, pr.merge_commit_sha, CalculationStatus.FAILURE
    )
