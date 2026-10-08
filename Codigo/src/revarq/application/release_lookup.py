"""Acesso às releases estáveis (R0 a R5) de cada repositório."""

from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime
from itertools import pairwise

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.rules.window_assigner import WindowAssigner

__all__ = ["ReleaseLookup"]


class ReleaseLookup:
    """Índice de ``releases_Pn.csv`` por repositório.

    A construção só agrupa. Um índice repetido num repositório é dado ruim só dele e
    é detectado no acesso, para falhar apenas a unidade daquele repositório.
    """

    def __init__(self, records: Sequence[ReleaseRecord]) -> None:
        self._by_repo = _group(records)

    def of(self, repo: RepoId) -> tuple[ReleaseRecord, ...]:
        """Releases do repositório, ordenadas pelo índice e sem índice repetido."""
        releases = self._by_repo.get(repo)
        if not releases:
            raise ContractViolation(f"no releases for repository: {repo}")
        _require_unique(repo, releases)
        return tuple(releases)

    def assigner(self, repo: RepoId) -> WindowAssigner:
        """Atribuidor de janelas; exige ao menos 2 releases consecutivas desde R0."""
        return WindowAssigner(self.of(repo))

    def at(self, repo: RepoId, index: ReleaseIndex) -> ReleaseRecord:
        """Release do índice; ``ContractViolation`` se o repositório não a tem."""
        for release in self.of(repo):
            if release.release_index == index:
                return release
        raise ContractViolation(f"repository {repo} has no release {index}")

    def nearest(self, repo: RepoId, moment: datetime) -> ReleaseRecord:
        """A release mais próxima de ``moment``: ``R0`` até a sua data, senão a última.

        Serve ao PR que está fora das janelas por release (só na grade fixa) e precisa de um
        layout de módulos: usa-se o da release mais próxima, até o layout congelado do Plano 10.
        """
        releases = self.of(repo)
        return releases[0] if moment <= releases[0].release_date else releases[-1]

    def sha_set(self, repo: RepoId) -> frozenset[Sha]:
        """SHAs de commit das releases do repositório."""
        return frozenset(release.commit_sha for release in self.of(repo))


def _group(records: Sequence[ReleaseRecord]) -> dict[RepoId, list[ReleaseRecord]]:
    grouped: defaultdict[RepoId, list[ReleaseRecord]] = defaultdict(list)
    for record in records:
        grouped[record.repo_id].append(record)
    for releases in grouped.values():
        releases.sort(key=lambda release: release.release_index)
    return dict(grouped)


def _require_unique(repo: RepoId, releases: list[ReleaseRecord]) -> None:
    for earlier, later in pairwise(releases):
        if earlier.release_index == later.release_index:
            raise ContractViolation(f"repository {repo} repeats release {later.release_index}")
