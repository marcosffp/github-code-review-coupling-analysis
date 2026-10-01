"""Linha de ``acoplamento_Pn.csv``."""

from dataclasses import dataclass

from revarq.domain.models.invariants import require_non_negative, require_unit_interval
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha

__all__ = ["CouplingRecord"]


@dataclass(frozen=True, slots=True)
class CouplingRecord:
    repo_id: RepoId
    release_index: ReleaseIndex
    commit_sha: Sha
    module: str
    afferent: int
    efferent: int
    instability: float | None
    extractor: str

    def __post_init__(self) -> None:
        require_non_negative(self.afferent, "afferent")
        require_non_negative(self.efferent, "efferent")
        if self.instability is not None:
            require_unit_interval(self.instability, "instability")
