"""Mede o custo de cada etapa de um candidato: tempo, CPU, pedidos e espera de rate limit."""

import time
from collections.abc import Callable
from datetime import datetime, timedelta

from revarq.application.funnel_v13.evidence import (
    CandidateEvidence,
    PullRequestHarvest,
    StructuralMeasures,
)
from revarq.domain.funnel.events import StageCost
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.ports.request_activity import RequestActivity

__all__ = ["InstrumentedEvidence"]


class InstrumentedEvidence:
    """Decorador de ``CandidateEvidence`` que guarda um ``StageCost`` por etapa.

    O decorador é de um candidato só, que roda inteiro numa thread; por isso as leituras da
    atividade por thread dão o custo exato. Uma etapa que levanta erro também é medida (o
    custo foi gasto), e o erro segue adiante. Serve de camada mais externa: o custo inclui os
    acertos do livro de evidência, que custam quase nada.
    """

    def __init__(
        self,
        inner: CandidateEvidence,
        activity: RequestActivity,
        now: Callable[[], datetime],
        cpu: Callable[[], float] = time.thread_time,
    ) -> None:
        self._inner = inner
        self._activity = activity
        self._now = now
        self._cpu = cpu
        self._costs: dict[str, StageCost] = {}

    @property
    def costs(self) -> dict[str, StageCost]:
        return dict(self._costs)

    def metadata(self) -> RepositoryMetadata:
        return self._measured("universe", self._inner.metadata)

    def merged_pr_count(self) -> int:
        return self._measured("t6", self._inner.merged_pr_count)

    def harvest(self) -> PullRequestHarvest:
        return self._measured("harvest", self._inner.harvest, kept=lambda value: value.total)

    def structure(self) -> StructuralMeasures:
        return self._measured("structure", self._inner.structure)

    def _measured[T](
        self, stage: str, call: Callable[[], T], kept: Callable[[T], int] | None = None
    ) -> T:
        started, cpu_before, before = self._now(), self._cpu(), self._activity.snapshot()
        kept_items = 0
        try:
            value = call()
            kept_items = 0 if kept is None else kept(value)
            return value
        finally:
            spent = self._activity.snapshot().minus(before)
            this = StageCost(
                started,
                max(self._now(), started),
                max(self._cpu() - cpu_before, 0.0),
                spent.graphql_requests,
                spent.rest_requests,
                spent.search_requests,
                max(spent.rate_limit_wait_seconds, 0.0),
                max(spent.discarded, 0),
                kept_items,
            )
            before_cost = self._costs.get(stage)
            self._costs[stage] = this if before_cost is None else _joined(before_cost, this)


def _joined(first: StageCost, second: StageCost) -> StageCost:
    """Uma etapa pode ser consultada mais de uma vez (a segunda vem do livro): soma as duas.

    A duração é a soma das durações, não o intervalo entre o primeiro início e o último fim:
    entre as duas consultas o funil pode ter feito outra etapa inteira (a segunda consulta do T6,
    para o portão do clone, vem depois da coleta de PRs).
    """
    started = min(first.started_at, second.started_at)
    return StageCost(
        started,
        started + timedelta(seconds=first.seconds + second.seconds),
        first.cpu_seconds + second.cpu_seconds,
        first.graphql_requests + second.graphql_requests,
        first.rest_requests + second.rest_requests,
        first.search_requests + second.search_requests,
        first.rate_limit_wait_seconds + second.rate_limit_wait_seconds,
        first.discarded + second.discarded,
        first.kept + second.kept,
    )
