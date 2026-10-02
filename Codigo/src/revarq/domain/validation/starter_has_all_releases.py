"""Regra 3.9: repositório titular tem R0..R(n-1) em releases e os mesmos índices em acoplamento."""

from collections.abc import Iterable

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus
from revarq.domain.models.sha import Sha
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["StarterHasAllReleases"]

_RELEASES_FILE = "releases.csv"
_COUPLING_FILE = "acoplamento.csv"
_DEFAULT_EXPECTED_RELEASES = 6


class StarterHasAllReleases:
    code = "starter_has_all_releases"

    def __init__(self, expected_releases: int = _DEFAULT_EXPECTED_RELEASES) -> None:
        if expected_releases < 1:
            raise ContractViolation(f"expected_releases must be >= 1, got {expected_releases}")
        self.expected_releases = expected_releases

    def check(self, dataset: ContractDataset) -> list[Violation]:
        starters = sorted(
            (r for r in dataset.repositories if r.status is RepositoryStatus.STARTER),
            key=_repo_value,
        )
        released = _positions_by_repo((r.repo_id, r.release_index) for r in dataset.releases)
        coupled = _positions_by_repo((c.repo_id, c.release_index) for c in dataset.couplings)
        release_commits = {
            (r.repo_id, r.release_index.position): r.commit_sha for r in dataset.releases
        }
        mismatched = _commit_mismatches(dataset, release_commits)
        violations: list[Violation] = []
        for starter in starters:
            repo_id = starter.repo_id
            violations.extend(
                self._check_repo(
                    repo_id,
                    released.get(repo_id, set()),
                    coupled.get(repo_id, set()),
                    mismatched.get(repo_id, set()),
                )
            )
        return violations

    def _check_repo(
        self, repo_id: RepoId, released: set[int], coupled: set[int], mismatched: set[int]
    ) -> list[Violation]:
        required = set(range(self.expected_releases))
        extra_releases = {position for position in released if position not in required}
        extra_couplings = {position for position in coupled if position not in required}
        unmatched = {position for position in coupled - released if position in required}
        return [
            *self._violations(repo_id, _RELEASES_FILE, required - released, "release is missing"),
            *self._violations(
                repo_id, _RELEASES_FILE, extra_releases, "release index is beyond the expected"
            ),
            *self._violations(
                repo_id, _COUPLING_FILE, required - coupled, "coupling rows are missing"
            ),
            *self._violations(
                repo_id, _COUPLING_FILE, extra_couplings, "coupling index is beyond the expected"
            ),
            *self._violations(
                repo_id, _COUPLING_FILE, unmatched, "coupling rows have no matching release"
            ),
            *self._violations(
                repo_id, _COUPLING_FILE, mismatched, "coupling commit differs from release commit"
            ),
        ]

    def _violations(
        self, repo_id: RepoId, file: str, positions: set[int], message: str
    ) -> list[Violation]:
        return [
            Violation(self.code, file, f"{repo_id.value}:{ReleaseIndex(position).label}", message)
            for position in sorted(positions)
        ]


def _commit_mismatches(
    dataset: ContractDataset, release_commits: dict[tuple[RepoId, int], Sha]
) -> dict[RepoId, set[int]]:
    mismatched: dict[RepoId, set[int]] = {}
    for record in dataset.couplings:
        position = record.release_index.position
        expected = release_commits.get((record.repo_id, position))
        if expected is not None and expected != record.commit_sha:
            mismatched.setdefault(record.repo_id, set()).add(position)
    return mismatched


def _repo_value(record: RepositoryRecord) -> str:
    return record.repo_id.value


def _positions_by_repo(pairs: Iterable[tuple[RepoId, ReleaseIndex]]) -> dict[RepoId, set[int]]:
    grouped: dict[RepoId, set[int]] = {}
    for repo_id, index in pairs:
        grouped.setdefault(repo_id, set()).add(index.position)
    return grouped
