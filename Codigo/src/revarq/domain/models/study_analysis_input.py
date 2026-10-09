"""Dados lidos uma vez e compartilhados pelas análises do protocolo (RQ1 a RQ4)."""

from collections.abc import Iterable
from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.module_window_sar_record import ModuleWindowSarRecord
from revarq.domain.models.pr_edge_record import PullRequestEdgeRecord
from revarq.domain.models.pr_edge_status import PrEdgeStatus
from revarq.domain.models.pull_request_sar_record import PullRequestSarRecord

__all__ = ["StudyAnalysisInput"]


@dataclass(frozen=True, slots=True, eq=False)
class StudyAnalysisInput:
    """Os PRs da população principal, as respostas de acoplamento e as unidades módulo x janela.

    As três tabelas podem vir vazias (a etapa que as grava ainda não rodou): quem usa cada uma
    exige a sua com ``require_*``, e uma análise sem a sua tabela falha sem derrubar as outras.
    """

    pull_requests: tuple[PullRequestSarRecord, ...]
    pr_edges: tuple[PullRequestEdgeRecord, ...]
    module_windows: tuple[ModuleWindowSarRecord, ...]

    def __post_init__(self) -> None:
        _require_unique(
            ((row.repo_id.value, row.pr_id) for row in self.pull_requests), "PR metric row"
        )
        _require_unique(((edge.repo_id.value, edge.pr_id) for edge in self.pr_edges), "PR edge row")
        _require_unique(
            ((unit.repo_id.value, unit.module, unit.window) for unit in self.module_windows),
            "module window row",
        )

    def languages(self) -> tuple[Language, ...]:
        """Linguagens presentes nos PRs e nas unidades, em ordem alfabética."""
        found = {row.language for row in self.pull_requests}
        found.update(unit.language for unit in self.module_windows)
        return tuple(sorted(found, key=lambda language: language.value))

    def require_pull_requests(self) -> tuple[PullRequestSarRecord, ...]:
        if not self.pull_requests:
            raise ContractViolation("no metricas_pr_sar rows; run revarq-compute-metrics first")
        return self.pull_requests

    def require_module_windows(self) -> tuple[ModuleWindowSarRecord, ...]:
        if not self.module_windows:
            raise ContractViolation(
                "no metricas_modulo_janela rows; run revarq-compute-metrics first"
            )
        return self.module_windows

    def ok_edges(self) -> dict[tuple[str, int], PullRequestEdgeRecord]:
        """As respostas de acoplamento com ``status`` ``ok``, pela chave ``(repo_id, pr_id)``."""
        edges = {
            (edge.repo_id.value, edge.pr_id): edge
            for edge in self.pr_edges
            if edge.status is PrEdgeStatus.OK
        }
        if not edges:
            raise ContractViolation("no pr_arestas row with status ok; run revarq-extract-pr-edges")
        return edges


def _require_unique[K](keys: Iterable[K], what: str) -> None:
    seen: set[K] = set()
    for key in keys:
        if key in seen:
            raise ContractViolation(f"duplicated {what}: {key}")
        seen.add(key)
