"""Evidências de repositório em memória, com padrões que passam em todos os critérios."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import MappingProxyType

from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.window_index import WindowIndex

__all__ = ["FakeEvidence"]

_NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _passing_metadata() -> RepositoryMetadata:
    return RepositoryMetadata(
        repo_id=RepoId("psf", "requests"),
        primary_language="Python",
        stars=5000,
        merged_pr_total=2000,
        last_commit_at=datetime(2025, 12, 25, tzinfo=UTC),
        default_branch="main",
        has_build_manifest=True,
        description="HTTP for humans",
        topics=("http", "client"),
    )


def _passing_windows() -> Mapping[WindowIndex, int]:
    return MappingProxyType({WindowIndex(number): 4 for number in range(1, 6)})


@dataclass(frozen=True, slots=True)
class FakeEvidence:
    """Um campo por método de ``RepositoryEvidence``."""

    repository_metadata: RepositoryMetadata = field(default_factory=_passing_metadata)
    current_time: datetime = _NOW
    stable_releases: int = 10
    merged_prs_24m: int = 200
    human_reviewers: int = 10
    reviewed: float = 0.9
    bots: float = 0.1
    eligible_windows: Mapping[WindowIndex, int] = field(default_factory=_passing_windows)
    merged_at: float = 1.0
    modules: int = 10
    extractor_ok: bool = True

    def metadata(self) -> RepositoryMetadata:
        return self.repository_metadata

    def now(self) -> datetime:
        return self.current_time

    def stable_release_count(self) -> int:
        return self.stable_releases

    def merged_prs_last_24_months(self) -> int:
        return self.merged_prs_24m

    def distinct_human_reviewers(self) -> int:
        return self.human_reviewers

    def reviewed_ratio(self) -> float:
        return self.reviewed

    def bot_ratio(self) -> float:
        return self.bots

    def eligible_prs_per_window(self) -> Mapping[WindowIndex, int]:
        return self.eligible_windows

    def merged_at_ratio(self) -> float:
        return self.merged_at

    def module_count(self) -> int:
        return self.modules

    def extractor_succeeds(self) -> bool:
        return self.extractor_ok
