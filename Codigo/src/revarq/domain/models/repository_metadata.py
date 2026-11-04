"""Metadados do repositório usados pelos critérios C1 a C4 e pelos de universo do protocolo."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.models.invariants import (
    require_non_blank,
    require_non_negative,
    require_unit_interval,
)
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.timestamps import require_aware

__all__ = ["RepositoryMetadata"]


@dataclass(frozen=True, slots=True)
class RepositoryMetadata:
    """``primary_language_share`` é a fração, em bytes, da linguagem principal (``None`` se
    desconhecida). ``vendored_ratio`` aproxima a parcela de código vendorizado (veja o
    adaptador do GitHub). ``has_ci`` é a presença de integração contínua na raiz (``None`` =
    não foi possível saber)."""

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
    created_at: datetime | None = None
    license_spdx: str | None = None
    primary_language_share: float | None = None
    has_gitmodules: bool = False
    vendored_ratio: float = 0.0
    pushed_at: datetime | None = None
    database_id: int | None = None
    is_template: bool = False
    disk_usage_kb: int | None = None
    has_ci: bool | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "topics", tuple(self.topics))
        require_non_negative(self.stars, "stars")
        require_non_negative(self.merged_pr_total, "merged_pr_total")
        require_aware(self.last_commit_at, "last_commit_at")
        require_non_blank(self.default_branch, "default_branch")
        require_unit_interval(self.vendored_ratio, "vendored_ratio")
        if self.created_at is not None:
            require_aware(self.created_at, "created_at")
        if self.pushed_at is not None:
            require_aware(self.pushed_at, "pushed_at")
        if self.disk_usage_kb is not None:
            require_non_negative(self.disk_usage_kb, "disk_usage_kb")
        if self.primary_language_share is not None:
            require_unit_interval(self.primary_language_share, "primary_language_share")
