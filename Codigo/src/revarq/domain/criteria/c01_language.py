"""C1: a linguagem principal do repositório é a linguagem do estudo."""

from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.models.language import Language

__all__ = ["LanguageCriterion"]


class LanguageCriterion:
    code: str = "C1"

    def __init__(self, expected: Language) -> None:
        self._expected = expected

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        actual = evidence.metadata().primary_language
        passed = actual is not None and actual.lower() == self._expected.value
        comparison = "==" if passed else "!="
        detail = f"primary_language={actual!r} {comparison} {self._expected.value}"
        return CriterionResult(self.code, passed, detail)
