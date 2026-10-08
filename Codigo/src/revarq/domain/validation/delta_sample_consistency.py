"""Regra 3.9: ``amostra_delta`` bate com delta_pr e cada titular tem a amostra esperada.

A amostra de ΔI continua sendo escolhida entre os PRs que satisfazem a regra antiga de
elegibilidade (autor humano, revisor humano e arquivo de produção); a coleta, porém, traz todos
os PRs. Por isso a regra confere também que cada PR marcado cumpre essa elegibilidade.
"""

from collections import Counter

from revarq.domain.errors import ContractViolation
from revarq.domain.models.pull_request_record import GHOST_LOGIN, PullRequestRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["DeltaSampleConsistency"]

_FILE = "pr_dados.csv"
_DELTA_FILE = "delta_pr.csv"
_DEFAULT_EXPECTED = 3


class DeltaSampleConsistency:
    code = "delta_sample_consistency"

    def __init__(self, expected: int = _DEFAULT_EXPECTED) -> None:
        if expected < 0:
            raise ContractViolation(f"expected must be >= 0, got {expected}")
        self.expected = expected

    def check(self, dataset: ContractDataset) -> list[Violation]:
        return [
            *self._flag_violations(dataset),
            *self._eligibility_violations(dataset),
            *self._orphan_violations(dataset),
            *self._size_violations(dataset),
        ]

    def _flag_violations(self, dataset: ContractDataset) -> list[Violation]:
        with_delta = {(delta.repo_id, delta.pr_id) for delta in dataset.deltas}
        ordered = sorted(dataset.pull_requests, key=lambda pr: (pr.repo_id.value, pr.pr_id))
        return [
            Violation(self.code, _FILE, f"{pr.repo_id.value}#{pr.pr_id}", _flag_message(pr))
            for pr in ordered
            if pr.in_delta_sample != ((pr.repo_id, pr.pr_id) in with_delta)
        ]

    def _eligibility_violations(self, dataset: ContractDataset) -> list[Violation]:
        ordered = sorted(dataset.pull_requests, key=lambda pr: (pr.repo_id.value, pr.pr_id))
        return [
            Violation(
                self.code,
                _FILE,
                f"{pr.repo_id.value}#{pr.pr_id}",
                "flagged as delta sample but fails the eligibility rule "
                "(human author, human reviewer and a production file)",
            )
            for pr in ordered
            if pr.in_delta_sample and not _is_eligible(pr)
        ]

    def _orphan_violations(self, dataset: ContractDataset) -> list[Violation]:
        known = {(pr.repo_id, pr.pr_id) for pr in dataset.pull_requests}
        orphans = {
            (delta.repo_id, delta.pr_id)
            for delta in dataset.deltas
            if (delta.repo_id, delta.pr_id) not in known
        }
        return [
            Violation(
                self.code, _DELTA_FILE, f"{repo_id.value}#{pr_id}", "delta_pr row has no PR row"
            )
            for repo_id, pr_id in sorted(orphans, key=lambda item: (item[0].value, item[1]))
        ]

    def _size_violations(self, dataset: ContractDataset) -> list[Violation]:
        sampled = Counter(pr.repo_id for pr in dataset.pull_requests if pr.in_delta_sample)
        starters = sorted(
            {r.repo_id for r in dataset.repositories if r.status is RepositoryStatus.STARTER},
            key=lambda repo_id: repo_id.value,
        )
        return [
            Violation(
                self.code,
                _FILE,
                repo_id.value,
                f"sample has {sampled[repo_id]} pull request(s), expected {self.expected}",
            )
            for repo_id in starters
            if sampled[repo_id] != self.expected
        ]


def _is_eligible(pr: PullRequestRecord) -> bool:
    human_author = not pr.author_is_bot and pr.author_login != GHOST_LOGIN
    return human_author and pr.had_human_review and pr.production_files >= 1


def _flag_message(pr: PullRequestRecord) -> str:
    if pr.in_delta_sample:
        return "flagged as delta sample but has no delta_pr row"
    return "has a delta_pr row but is not flagged as delta sample"
