"""Aplica a regra de descarte (c) e a de saída vazia logo abaixo do livro de evidência."""

from dataclasses import replace

from revarq.application.funnel_v13.evidence import (
    CandidateEvidence,
    PullRequestHarvest,
    StructuralMeasures,
)
from revarq.application.funnel_v13.fail_fast import FailFastGuard
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.ports.request_activity import RequestActivity

__all__ = ["DiscardGuardEvidence"]


class DiscardGuardEvidence:
    """Decorador de ``CandidateEvidence`` que confere a coleta de PRs antes de ela ser gravada.

    Fica entre a fonte e o livro de evidência de propósito: uma coleta que descartou demais
    levanta aqui e nunca chega ao livro, então a retentativa busca de novo em vez de reusar uma
    coleta ruim. Os descartes são os ``logger.failure`` da thread durante a coleta.
    """

    def __init__(
        self,
        inner: CandidateEvidence,
        repo: RepoId,
        activity: RequestActivity,
        guard: FailFastGuard,
    ) -> None:
        self._inner = inner
        self._repo = repo
        self._activity = activity
        self._guard = guard

    def metadata(self) -> RepositoryMetadata:
        return self._inner.metadata()

    def merged_pr_count(self) -> int:
        return self._inner.merged_pr_count()

    def harvest(self) -> PullRequestHarvest:
        before = self._activity.snapshot()
        harvest = self._inner.harvest()
        discarded = max(self._activity.snapshot().discarded - before.discarded, 0)
        self._guard.check_discards(self._repo.value, harvest.total, discarded)
        # o PR descartado depois do reparo é ilegível: entra no denominador do A3 e fora do
        # numerador, para a perda por descarte e por truncamento somarem na mesma razão
        return replace(harvest, total=harvest.total + discarded)

    def structure(self) -> StructuralMeasures:
        return self._inner.structure()
