"""Registros do funil v1.3: a decisão por RQ de cada candidato e a avaliação de cada critério."""

from dataclasses import dataclass
from datetime import datetime
from typing import Final

from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.eligibility import APPROVAL_RQ
from revarq.domain.funnel.states import CriterionState, Decision, Rq
from revarq.domain.models.invariants import require_non_blank
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.run_stamp import UNKNOWN_STAMP

__all__ = [
    "CRITERION_VERSION",
    "CriterionEvaluationRecord",
    "FunnelDecisionRecord",
    "RawEvidenceRecord",
]

CRITERION_VERSION: Final = "v1.3.3"
"""Versão dos critérios e limiares; mudá-la reavalia a evidência bruta sem nova rede.

v1.3.1 acrescenta T7 (idade mínima de 2 anos em 2026-10-24); as decisões v1.3.0 ficam gravadas.
v1.3.2 acrescenta a regra de módulo ``projects/*`` (TypeScript sem workspace nem ``src/``, monorepo
Angular), que muda o S1 desses repositórios.
v1.3.3 acrescenta a validade das respostas e da evidência que cobrem a janela do estudo (coleta
antes do corte e complemento depois); quem roda código anterior grava a versão antiga e a junção
recusa.
"""

_PERSISTENT_AFTER = 2


@dataclass(frozen=True, slots=True)
class FunnelDecisionRecord:
    """Linha de ``candidatos_decisao``: a decisão do candidato em cada RQ.

    ``position`` é a posição (de 1) na ordem global; ``attempts`` conta as avaliações. "Aprovado" e
    "resolvido" olham a RQ da meta (``APPROVAL_RQ``, a RQ4). Com essa RQ ``NAO_DETERMINADO`` e
    duas tentativas, a falha é persistente (``FALHA_PERSISTENTE``) e o candidato conta como
    resolvido, não aprovado, no relatório de atrito.
    """

    repo_id: RepoId
    language: Language
    position: int
    rq1: Decision
    rq2: Decision
    rq3: Decision
    rq4: Decision
    failed_criterion: str | None
    attempts: int = 1
    database_id: int | None = None
    execution_id: str = UNKNOWN_STAMP.execution_id
    run_id: str = UNKNOWN_STAMP.run_id
    commit_revarq: str = UNKNOWN_STAMP.commit_revarq
    tree_clean: bool = UNKNOWN_STAMP.tree_clean
    config_hash: str = UNKNOWN_STAMP.config_hash
    criterion_version: str = CRITERION_VERSION

    def __post_init__(self) -> None:
        if self.position < 1:
            raise ContractViolation(f"position must be at least 1, got {self.position}")
        if self.attempts < 1:
            raise ContractViolation(f"attempts must be at least 1, got {self.attempts}")
        if self.failed_criterion is not None:
            require_non_blank(self.failed_criterion, "failed_criterion")

    def decision_of(self, rq: Rq) -> Decision:
        return {Rq.RQ1: self.rq1, Rq.RQ2: self.rq2, Rq.RQ3: self.rq3, Rq.RQ4: self.rq4}[rq]

    @property
    def approved(self) -> bool:
        return self.decision_of(APPROVAL_RQ) is Decision.ELEGIVEL

    @property
    def persistent_failure(self) -> bool:
        return (
            self.decision_of(APPROVAL_RQ) is Decision.NAO_DETERMINADO
            and self.attempts >= _PERSISTENT_AFTER
        )

    @property
    def retryable(self) -> bool:
        """Há alguma RQ ``NAO_DETERMINADO`` e ainda cabe o passe final (uma reavaliação)."""
        undetermined = Decision.NAO_DETERMINADO in (self.rq1, self.rq2, self.rq3, self.rq4)
        return undetermined and self.attempts < _PERSISTENT_AFTER

    @property
    def resolved(self) -> bool:
        """Estado final para a regra de prefixo: tudo menos uma falha ainda retentável."""
        return (
            self.decision_of(APPROVAL_RQ) is not Decision.NAO_DETERMINADO or self.persistent_failure
        )


@dataclass(frozen=True, slots=True)
class CriterionEvaluationRecord:
    """Linha de ``candidatos_avaliacao``: um critério de um candidato para uma RQ, numa versão.

    A chave inclui ``criterion_version``: reavaliar com limiares novos acrescenta linhas e
    nunca apaga as da versão anterior.
    """

    repo_id: RepoId
    rq: Rq
    criterion: str
    state: CriterionState
    detail: str
    value: str | None = None
    threshold: str | None = None
    criterion_version: str = CRITERION_VERSION
    execution_id: str = UNKNOWN_STAMP.execution_id
    run_id: str = UNKNOWN_STAMP.run_id
    commit_revarq: str = UNKNOWN_STAMP.commit_revarq
    tree_clean: bool = UNKNOWN_STAMP.tree_clean
    config_hash: str = UNKNOWN_STAMP.config_hash

    def __post_init__(self) -> None:
        require_non_blank(self.criterion, "criterion")
        require_non_blank(self.detail, "detail")
        require_non_blank(self.criterion_version, "criterion_version")


@dataclass(frozen=True, slots=True)
class RawEvidenceRecord:
    """Linha de ``evidencia_bruta``: o que foi observado, sem decisão e sem versão de critério.

    A chave é ``(repo, resource, scope, request_hash, format)``. ``payload`` é JSON; ``format``
    é a versão do formato do payload, e um formato desconhecido é recusado, nunca adivinhado.
    """

    repo_id: RepoId
    resource: str
    scope: str
    request_hash: str
    format: str
    observed_at: datetime
    payload: str
    execution_id: str = UNKNOWN_STAMP.execution_id
    run_id: str = UNKNOWN_STAMP.run_id
    commit_revarq: str = UNKNOWN_STAMP.commit_revarq
    tree_clean: bool = UNKNOWN_STAMP.tree_clean
    config_hash: str = UNKNOWN_STAMP.config_hash

    def __post_init__(self) -> None:
        for name in ("resource", "scope", "request_hash", "format", "payload"):
            require_non_blank(getattr(self, name), name)
