"""Metadados do repositório usados pelos critérios C1 a C4."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.invariants import require_non_blank, require_non_negative
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.timestamps import require_aware

__all__ = ["RepositoryMetadata"]


@dataclass(frozen=True, slots=True)
class RepositoryMetadata:
    repo_id: RepoId
    primary_language: str | None
    stars: int
    merged_pr_total: int
    last_commit_at: datetime
    default_branch: str
    is_fork: bool = False
    is_archived: bool = False
    is_mirror: bool = False
    has_build_manifest: bool = False
    description: str = ""
    topics: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "topics", tuple(self.topics))
        require_non_negative(self.stars, "stars")
        require_non_negative(self.merged_pr_total, "merged_pr_total")
        require_aware(self.last_commit_at, "last_commit_at")
        require_non_blank(self.default_branch, "default_branch")
