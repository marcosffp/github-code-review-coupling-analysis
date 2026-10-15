"""O funil mede em etapas preguiçosas: cada fonte só é chamada se um critério a pede."""

from collections import Counter
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from revarq.application.selection.funnel_criteria import funnel_criteria
from revarq.application.selection.funnel_evaluation import evaluate_funnel
from revarq.application.selection.funnel_github_evidence import GitHubFunnelEvidence
from revarq.domain.criteria.funnel_thresholds import FunnelThresholds
from revarq.domain.errors import RepositoryUnavailable
from revarq.domain.models.commit_counts import CommitCounts
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.sha import Sha
from revarq.domain.models.structure_measures import StructureAssessment
from revarq.domain.rules.ai_agent_detector import AiAgentDetector
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.ports.candidate_prefetch import PrefetchedCandidate
from tests.fakes.builders import pull_request, review, review_comment
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_funnel_evidence import passing_metadata
from tests.fakes.structure_builders import structure_measures

_REPO = RepoId("psf", "requests")
_GRID = FixedWindowGrid(date(2025, 12, 31), 30, 4)
_THRESHOLDS = FunnelThresholds(
    min_window_prs=1,
    max_window_prs=1000,
    min_median_reviewed_per_window=0.0,
    max_low_window_fraction=1.0,
    min_inline_ratio=0.0,
    max_inline_ratio=1.0,
)
_CRITERIA = funnel_criteria(_THRESHOLDS)


class _Sources:
    """Uma fonte falsa por porta, todas contando as chamadas."""

    def __init__(
        self,
        metadata: RepositoryMetadata,
        window_prs: int,
        prs: Sequence[PullRequest],
        commits: CommitCounts,
    ) -> None:
        self._metadata, self._window_prs, self._prs, self._commits = (
            metadata,
            window_prs,
            tuple(prs),
            commits,
        )
        self.calls: Counter[str] = Counter()

    def metadata(self, repo: RepoId) -> RepositoryMetadata:
        self.calls["metadata"] += 1
        return self._metadata

    def merged_count_between(self, repo: RepoId, start: datetime, end: datetime) -> int:
        self.calls["count"] += 1
        return self._window_prs

    def merged_between(self, repo: RepoId, base: str, start: datetime, end: datetime):  # type: ignore[no-untyped-def]
        self.calls["prs"] += 1
        return self._prs

    def commit_counts(self, repo: RepoId, start: datetime, end: datetime) -> CommitCounts:
        self.calls["commits"] += 1
        return self._commits

    def measure(self, prs: Sequence[PullRequest]) -> StructureAssessment:
        self.calls["structure"] += 1
        return StructureAssessment(structure_measures())


def _prs(*, reviewed: bool) -> list[PullRequest]:
    found = []
    for number in range(1, 9):
        merged = _GRID.snapshot_moment(1 + (number - 1) % 4) - timedelta(days=1)
        extra = {}
        if reviewed:
            extra = {
                "reviews": (review("bob", merged),),
                "review_comments": (review_comment("bob", "a.py", merged),),
            }
        found.append(
            pull_request(
                number=number,
                created_at=merged - timedelta(days=1),
                merged_at=merged,
                parent_shas=(Sha("b" * 40), Sha("c" * 40)),
                **extra,
            )
        )
    return found


def _evaluate(sources: _Sources):  # type: ignore[no-untyped-def]
    return evaluate_funnel(_REPO, Language.PYTHON, _evidence(sources), _CRITERIA)


def _sources(*, reviewed: bool = True, window_prs: int = 500, **metadata: object) -> _Sources:
    return _Sources(
        passing_metadata(**metadata), window_prs, _prs(reviewed=reviewed), CommitCounts(100, 10)
    )


def test_a_candidate_rejected_by_r1_never_scans_the_commits() -> None:
    sources = _sources(reviewed=False)

    result = _evaluate(sources)

    assert result.candidate.failed_criterion == "R1"
    assert sources.calls["prs"] == 1
    assert sources.calls["commits"] == 0
    assert sources.calls["structure"] == 0
    # o funil guarda as medidas dos PRs e deixa as de commits vazias
    assert result.funnel.merged_prs == 8
    assert result.funnel.window_count == 4
    assert result.funnel.commits_total is None
    assert result.funnel.commits_without_pr is None
    assert result.candidate.merged_pr_total == 8


def test_a_candidate_rejected_by_a3_never_downloads_the_pull_requests() -> None:
    sources = _sources(window_prs=5)
    strict = FunnelThresholds(min_window_prs=100)

    evidence_result = evaluate_funnel(
        _REPO,
        Language.PYTHON,
        _evidence(sources),
        funnel_criteria(strict),
    )

    assert evidence_result.candidate.failed_criterion == "A3"
    assert sources.calls["count"] == 1
    assert sources.calls["prs"] == 0
    assert sources.calls["commits"] == 0
    assert evidence_result.funnel.window_prs == 5
    assert evidence_result.funnel.merged_prs is None


def test_an_accepted_candidate_calls_each_source_once() -> None:
    sources = _sources()

    result = _evaluate(sources)

    assert result.failure is None
    assert dict(sources.calls) == {
        "metadata": 1,
        "count": 1,
        "prs": 1,
        "commits": 1,
        "structure": 1,
    }
    assert (result.funnel.commits_total, result.funnel.commits_without_pr) == (100, 10)
    assert result.funnel.merged_prs == 8


def test_a_candidate_rejected_by_r3_records_both_the_pr_and_the_commit_counts() -> None:
    sources = _Sources(passing_metadata(), 500, _prs(reviewed=True), CommitCounts(100, 60))

    result = _evaluate(sources)

    assert result.candidate.failed_criterion == "R3"
    assert sources.calls["structure"] == 0
    assert (result.funnel.merged_prs, result.funnel.commits_without_pr) == (8, 60)


def _evidence(sources: _Sources) -> GitHubFunnelEvidence:
    any_source: Any = sources
    return GitHubFunnelEvidence(
        _REPO,
        any_source,
        any_source,
        any_source,
        any_source,
        FakeClock(datetime(2026, 1, 1, tzinfo=UTC)),
        grid=_GRID,
        bots=BotDetector(),
        ai_agents=AiAgentDetector(),
        excluded=(),
        low_window_prs=_THRESHOLDS.low_window_prs,
        structure=any_source,
    )


def test_a_preloaded_candidate_runs_the_cheap_criteria_without_individual_calls() -> None:
    sources = _sources()
    preloaded = PrefetchedCandidate(sources._metadata, 500)
    any_source: Any = sources
    evidence = GitHubFunnelEvidence(
        _REPO,
        any_source,
        any_source,
        any_source,
        any_source,
        FakeClock(datetime(2026, 1, 1, tzinfo=UTC)),
        grid=_GRID,
        bots=BotDetector(),
        ai_agents=AiAgentDetector(),
        excluded=(),
        low_window_prs=_THRESHOLDS.low_window_prs,
        structure=any_source,
        preloaded=preloaded,
    )

    result = evaluate_funnel(_REPO, Language.PYTHON, evidence, _CRITERIA)

    assert result.failure is None
    assert sources.calls["metadata"] == 0
    assert sources.calls["count"] == 0
    assert result.funnel.window_prs == 500


def test_a_preloaded_error_is_raised_only_when_a_criterion_asks() -> None:
    sources = _sources()
    any_source: Any = sources
    evidence = GitHubFunnelEvidence(
        _REPO,
        any_source,
        any_source,
        any_source,
        any_source,
        FakeClock(datetime(2026, 1, 1, tzinfo=UTC)),
        grid=_GRID,
        bots=BotDetector(),
        ai_agents=AiAgentDetector(),
        excluded=(),
        low_window_prs=1,
        structure=any_source,
        preloaded=PrefetchedCandidate(error=RepositoryUnavailable("gone")),
    )

    with pytest.raises(RepositoryUnavailable):
        evaluate_funnel(_REPO, Language.PYTHON, evidence, _CRITERIA)
    assert sources.calls["metadata"] == 0
