"""Conjunto de dados de um integrante, sobre o qual as regras da 3.9 rodam."""

from dataclasses import dataclass

from revarq.domain.models.coupling_record import CouplingRecord
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.edge_record import EdgeRecord
from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord

__all__ = ["ContractDataset"]


@dataclass(frozen=True, slots=True)
class ContractDataset:
    repositories: tuple[RepositoryRecord, ...]
    releases: tuple[ReleaseRecord, ...]
    pull_requests: tuple[PullRequestRecord, ...]
    edges: tuple[EdgeRecord, ...]
    couplings: tuple[CouplingRecord, ...]
    deltas: tuple[DeltaRecord, ...]
    justified_short_repos: frozenset[RepoId] = frozenset()
