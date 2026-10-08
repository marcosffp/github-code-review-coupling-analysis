"""Regra 3.9: a janela de cada PR é a que as releases do repositório determinam."""

from collections import defaultdict
from collections.abc import Sequence

from revarq.domain.errors import ContractViolation
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.rules.window_assigner import WindowAssigner
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["WindowMatchesReleases"]

_PR_FILE = "pr_dados.csv"
_RELEASES_FILE = "releases.csv"


class WindowMatchesReleases:
    code = "window_matches_releases"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        releases_by_repo = _group_releases(dataset.releases)
        pull_requests_by_repo = _group_pull_requests(dataset.pull_requests)
        violations: list[Violation] = []
        for repo_id in sorted(pull_requests_by_repo, key=lambda repo: repo.value):
            violations.extend(
                self._check_repo(
                    repo_id, releases_by_repo.get(repo_id, []), pull_requests_by_repo[repo_id]
                )
            )
        return violations

    def _check_repo(
        self,
        repo_id: RepoId,
        releases: Sequence[ReleaseRecord],
        pull_requests: Sequence[PullRequestRecord],
    ) -> list[Violation]:
        try:
            assigner = WindowAssigner(releases)
        except ContractViolation as error:
            return [
                self._violation(_RELEASES_FILE, repo_id.value, f"cannot assign windows: {error}")
            ]
        violations: list[Violation] = []
        for pr in pull_requests:
            expected = assigner.window_of(pr.merged_at)
            if expected != pr.window:
                message = _mismatch_message(pr, expected)
                violations.append(self._violation(_PR_FILE, _pr_key(pr), message))
        return violations

    def _violation(self, file: str, key: str, message: str) -> Violation:
        return Violation(self.code, file, key, message)


def _group_releases(releases: Sequence[ReleaseRecord]) -> dict[RepoId, list[ReleaseRecord]]:
    grouped: dict[RepoId, list[ReleaseRecord]] = defaultdict(list)
    for release in sorted(releases, key=lambda item: item.release_index):
        grouped[release.repo_id].append(release)
    return grouped


def _group_pull_requests(
    pull_requests: Sequence[PullRequestRecord],
) -> dict[RepoId, list[PullRequestRecord]]:
    grouped: dict[RepoId, list[PullRequestRecord]] = defaultdict(list)
    for pr in sorted(pull_requests, key=lambda item: item.pr_id):
        grouped[pr.repo_id].append(pr)
    return grouped


def _pr_key(pr: PullRequestRecord) -> str:
    return f"{pr.repo_id.value}#{pr.pr_id}"


def _mismatch_message(pr: PullRequestRecord, expected: WindowIndex | None) -> str:
    expected_label = "no window" if expected is None else expected.label
    actual_label = "empty" if pr.window is None else pr.window.label
    return f"window is {actual_label}, releases give {expected_label}"
