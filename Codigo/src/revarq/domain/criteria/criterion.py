"""Resultado de um critério de aceitação e o contrato que todo critério cumpre."""

from dataclasses import dataclass, field
from typing import Protocol

from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.models.invariants import require_non_blank

__all__ = ["Criterion", "CriterionResult", "RepositoryCriterion"]


@dataclass(frozen=True, slots=True)
class CriterionResult:
    code: str
    passed: bool
    detail: str
    value: str | None = field(default=None, compare=False)
    threshold: str | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        require_non_blank(self.code, "code")
        require_non_blank(self.detail, "detail")


class Criterion[E](Protocol):
    """Critério sobre um tipo de evidência ``E``."""

    code: str

    def evaluate(self, evidence: E) -> CriterionResult: ...


RepositoryCriterion = Criterion[RepositoryEvidence]
