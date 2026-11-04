"""Eventos do funil (seção 8.3): uma linha por candidato, etapa e tentativa."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.states import CriterionOutcome, CriterionState, Rq
from revarq.domain.models.invariants import require_non_blank, require_non_negative
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.run_stamp import UNKNOWN_STAMP
from revarq.domain.models.timestamps import require_aware

__all__ = [
    "STAGES",
    "STAGE_CRITERIA",
    "FunnelEventRecord",
    "StageCost",
    "event_result",
    "stage_outcomes",
]

STAGES: Final = ("universe", "t6", "harvest", "structure")
"""Etapas na ordem de custo crescente; cada uma é um recurso diferente."""

# A2 não entra: depende dos 14 snapshots intermediários, que vêm depois desta etapa.

STAGE_CRITERIA: Final[Mapping[str, tuple[str, ...]]] = {
    "universe": ("T1", "T2", "T5", "T7"),
    "t6": ("T6",),
    "harvest": ("A1", "A3"),
    "structure": ("S2", "S1"),
}

_RESULTS: Final = ("PASSA", "REPROVA", "INDET", "FALHA", "FP")
_SEVERITY: Final = {
    CriterionState.REPROVA: 4,
    CriterionState.FALHA_PERSISTENTE: 3,
    CriterionState.FALHA: 3,
    CriterionState.INDETERMINADO: 2,
    CriterionState.PASSA: 1,
}


@dataclass(frozen=True, slots=True)
class StageCost:
    """O que uma etapa custou ao candidato, medido na thread que a executou.

    ``discarded`` são as entidades descartadas e registradas durante a etapa e ``kept`` as que
    ela devolveu (só a coleta de PRs preenche ``kept``).
    """

    started_at: datetime
    finished_at: datetime
    cpu_seconds: float = 0.0
    graphql_requests: int = 0
    rest_requests: int = 0
    search_requests: int = 0
    rate_limit_wait_seconds: float = 0.0
    discarded: int = 0
    kept: int = 0

    def __post_init__(self) -> None:
        require_aware(self.started_at, "started_at")
        require_aware(self.finished_at, "finished_at")
        if self.finished_at < self.started_at:
            raise ContractViolation("finished_at must not precede started_at")
        for name in (
            "cpu_seconds",
            "graphql_requests",
            "rest_requests",
            "search_requests",
            "rate_limit_wait_seconds",
            "discarded",
            "kept",
        ):
            require_non_negative(getattr(self, name), name)

    @property
    def seconds(self) -> float:
        return (self.finished_at - self.started_at).total_seconds()


@dataclass(frozen=True, slots=True)
class FunnelEventRecord:
    """Linha de ``funil_evento``.

    ``result`` é ``PASSA``, ``REPROVA``, ``INDET``, ``FALHA`` ou ``FP`` (falha persistente);
    ``reason``, ``value`` e ``threshold`` vêm do critério que decidiu o resultado da etapa.
    Pontos GraphQL, bytes de git e disco ainda não são medidos.
    """

    repo_id: RepoId
    language: Language
    stage: str
    round: int
    attempt: int
    result: str
    reason: str
    value: str | None
    threshold: str | None
    criterion_version: str
    started_at: datetime
    finished_at: datetime
    rate_limit_wait_seconds: float
    graphql_requests: int
    rest_requests: int
    search_requests: int
    cpu_seconds: float
    run_id: str
    execution_id: str = UNKNOWN_STAMP.execution_id
    commit_revarq: str = UNKNOWN_STAMP.commit_revarq
    tree_clean: bool = UNKNOWN_STAMP.tree_clean
    config_hash: str = UNKNOWN_STAMP.config_hash

    def __post_init__(self) -> None:
        if self.stage not in STAGES:
            raise ContractViolation(f"unknown stage: {self.stage!r}")
        if self.result not in _RESULTS:
            raise ContractViolation(f"unknown event result: {self.result!r}")
        if self.round < 1 or self.attempt < 1:
            raise ContractViolation("round and attempt must be at least 1")
        require_non_blank(self.reason, "reason")
        require_non_blank(self.run_id, "run_id")
        require_aware(self.started_at, "started_at")
        require_aware(self.finished_at, "finished_at")

    @property
    def seconds(self) -> float:
        return (self.finished_at - self.started_at).total_seconds()

    @property
    def requests(self) -> int:
        return self.graphql_requests + self.rest_requests + self.search_requests


_STAGE_RQS: Final[Mapping[str, tuple[Rq, ...]]] = {
    "universe": (Rq.RQ1,),
    "t6": (Rq.RQ1,),
    "harvest": (Rq.RQ1,),
    "structure": (Rq.RQ2, Rq.RQ3, Rq.RQ4),
}


def stage_outcomes(
    stage: str, outcomes: Mapping[Rq, Mapping[str, CriterionOutcome]]
) -> list[CriterionOutcome]:
    """Os critérios da etapa, uma vez cada, na pior ocorrência entre as RQs que a etapa decide.

    As três primeiras etapas são o portão geral e valem pela RQ1: A1 com 30 autores humanos é
    exigência das RQs estruturais e não pode reprovar a etapa de um candidato aprovado. A
    estrutura só existe para RQ2 a RQ4.
    """
    worst: dict[str, CriterionOutcome] = {}
    for rq in _STAGE_RQS[stage]:
        for code in STAGE_CRITERIA[stage]:
            item = outcomes.get(rq, {}).get(code)
            if item is not None and (
                code not in worst or _SEVERITY[item.state] > _SEVERITY[worst[code].state]
            ):
                worst[code] = item
    return [worst[code] for code in STAGE_CRITERIA[stage] if code in worst]


def event_result(
    outcomes: Iterable[CriterionOutcome], *, persistent: bool
) -> tuple[str, CriterionOutcome | None]:
    """Resultado da etapa pelo pior critério e o critério que o decidiu.

    ``persistent`` marca a última tentativa: uma falha nela vira ``FP``.
    """
    ordered = sorted(outcomes, key=lambda item: -_SEVERITY[item.state])
    if not ordered:
        return "PASSA", None
    worst = ordered[0]
    if worst.state is CriterionState.REPROVA:
        return "REPROVA", worst
    if worst.state in (CriterionState.FALHA, CriterionState.FALHA_PERSISTENTE):
        return (
            "FP" if persistent or worst.state is CriterionState.FALHA_PERSISTENTE else "FALHA"
        ), worst
    if worst.state is CriterionState.INDETERMINADO:
        return "INDET", worst
    return "PASSA", worst
