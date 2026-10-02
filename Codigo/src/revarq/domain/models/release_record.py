"""Linha de ``releases_Pn.csv``."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware

__all__ = ["ReleaseRecord"]


@dataclass(frozen=True, slots=True)
class ReleaseRecord:
    repo_id: RepoId
    release_index: ReleaseIndex
    tag: str
    commit_sha: Sha
    release_date: datetime

    def __post_init__(self) -> None:
        require_aware(self.release_date, "release_date")
