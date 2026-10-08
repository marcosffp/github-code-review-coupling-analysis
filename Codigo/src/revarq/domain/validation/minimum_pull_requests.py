"""Regra 3.9: repositório titular tem o mínimo de PRs coletados (o censo), salvo justificativa."""

from collections import Counter

from revarq.domain.errors import ContractViolation
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["MinimumPullRequests"]

_FILE = "pr_dados.csv"
_DEFAULT_MINIMUM = 20


class MinimumPullRequests:
    code = "minimum_pull_requests"

    def __init__(self, minimum: int = _DEFAULT_MINIMUM) -> None:
        if minimum < 0:
            raise ContractViolation(f"minimum must be >= 0, got {minimum}")
        self.minimum = minimum

    def check(self, dataset: ContractDataset) -> list[Violation]:
        counts = Counter(pr.repo_id for pr in dataset.pull_requests)
        starters = sorted(
            {
                record.repo_id
                for record in dataset.repositories
                if record.status is RepositoryStatus.STARTER
            }
            - dataset.justified_short_repos,
            key=lambda repo_id: repo_id.value,
        )
        return [
            Violation(self.code, _FILE, repo_id.value, self._message(counts[repo_id]))
            for repo_id in starters
            if counts[repo_id] < self.minimum
        ]

    def _message(self, count: int) -> str:
        return f"repository has {count} pull request(s), minimum is {self.minimum}"
