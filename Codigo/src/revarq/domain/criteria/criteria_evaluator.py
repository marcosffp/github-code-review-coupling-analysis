"""Avalia os critérios em ordem e para no primeiro reprovado."""

from collections.abc import Sequence
from dataclasses import dataclass

from revarq.domain.criteria.criterion import CriterionResult, RepositoryCriterion
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.errors import ContractViolation

__all__ = ["CriteriaEvaluator", "CriteriaOutcome"]


@dataclass(frozen=True, slots=True)
class CriteriaOutcome:
    results: tuple[CriterionResult, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "results", tuple(self.results))
        if not self.results:
            raise ContractViolation("criteria outcome must have at least one result")

    @property
    def passed(self) -> bool:
        return all(result.passed for result in self.results)

    @property
    def failed_codes(self) -> tuple[str, ...]:
        return tuple(result.code for result in self.results if not result.passed)


class CriteriaEvaluator:
    def __init__(self, criteria: Sequence[RepositoryCriterion]) -> None:
        if not criteria:
            raise ContractViolation("at least one criterion is required")
        self._criteria = tuple(criteria)

    def evaluate(self, evidence: RepositoryEvidence) -> CriteriaOutcome:
        results: list[CriterionResult] = []
        for criterion in self._criteria:
            result = criterion.evaluate(evidence)
            results.append(result)
            if not result.passed:
                break
        return CriteriaOutcome(tuple(results))
