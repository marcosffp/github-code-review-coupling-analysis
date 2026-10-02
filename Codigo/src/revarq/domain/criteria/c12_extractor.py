"""C12: o extrator de dependências consegue processar o repositório."""

from revarq.domain.criteria.criterion import CriterionResult
from revarq.domain.criteria.repository_evidence import RepositoryEvidence

__all__ = ["ExtractorCriterion"]


class ExtractorCriterion:
    code: str = "C12"

    def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult:
        succeeded = evidence.extractor_succeeds()
        return CriterionResult(self.code, succeeded, f"extractor_succeeds={succeeded}")
