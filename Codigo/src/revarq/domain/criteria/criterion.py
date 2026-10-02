"""Resultado de um critério de aceitação e o contrato que todo critério cumpre."""

from dataclasses import dataclass
from typing import Protocol

from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.models.invariants import require_non_blank

__all__ = ["CriterionResult", "RepositoryCriterion"]


@dataclass(frozen=True, slots=True)
class CriterionResult:
    code: str
    passed: bool
    detail: str

    def __post_init__(self) -> None:
        require_non_blank(self.code, "code")
        require_non_blank(self.detail, "detail")


class RepositoryCriterion(Protocol):
    code: str

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult: ...
