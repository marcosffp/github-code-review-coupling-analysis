"""Evidência do funil em memória, com padrões que passam em todos os critérios."""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any

from revarq.domain.criteria.funnel_measures import FunnelMeasures
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.structure_measures import StructureAssessment
from tests.fakes.structure_builders import structure_measures

__all__ = ["NOW", "FakeFunnelEvidence", "passing_measures", "passing_metadata"]

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def passing_metadata(**overrides: Any) -> RepositoryMetadata:
    base = RepositoryMetadata(
        repo_id=RepoId("psf", "requests"),
        primary_language="Python",
        stars=5000,
        merged_pr_total=2000,
        last_commit_at=datetime(2025, 12, 25, tzinfo=UTC),
        default_branch="main",
        description="HTTP for humans",
        topics=("http", "client"),
        created_at=datetime(2019, 1, 1, tzinfo=UTC),
        license_spdx="Apache-2.0",
        primary_language_share=0.95,
    )
    return replace(base, **overrides)


def passing_measures(**overrides: Any) -> FunnelMeasures:
    base = FunnelMeasures(
        merged_prs=2000,
        human_authored_prs=1800,
        human_reviewed_prs=1500,
        bot_prs=200,
        commits_total=2500,
        commits_without_pr=250,
        inline_commented_prs=600,
        merge_count=1500,
        squash_count=400,
        unknown_count=100,
        median_reviewed_per_window=60.0,
        low_windows=0,
        window_count=24,
    )
    return replace(base, **overrides)


@dataclass(slots=True)
class FakeFunnelEvidence:
    repository_metadata: RepositoryMetadata = field(default_factory=passing_metadata)
    current_time: datetime = NOW
    excluded: bool = False
    window_prs: int = 2000
    funnel: FunnelMeasures = field(default_factory=passing_measures)
    assessment: StructureAssessment = field(
        default_factory=lambda: StructureAssessment(structure_measures())
    )
    calls: list[str] = field(default_factory=list)

    def metadata(self) -> RepositoryMetadata:
        self.calls.append("metadata")
        return self.repository_metadata

    def now(self) -> datetime:
        return self.current_time

    def is_excluded(self) -> bool:
        return self.excluded

    def window_pr_count(self) -> int:
        self.calls.append("window_pr_count")
        return self.window_prs

    def measures(self) -> FunnelMeasures:
        self.calls.append("measures")
        return self.funnel

    def computed_window_pr_count(self) -> int | None:
        return self.window_prs if "window_pr_count" in self.calls else None

    def computed_measures(self) -> FunnelMeasures | None:
        return self.funnel if "measures" in self.calls else None

    def structure(self) -> StructureAssessment:
        self.calls.append("structure")
        return self.assessment

    def computed_structure(self) -> StructureAssessment | None:
        return self.assessment if "structure" in self.calls else None
