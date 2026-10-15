from datetime import UTC, datetime
from typing import Any

import pytest

from revarq.domain.criteria.criterion import Criterion
from revarq.domain.criteria.funnel_activity import (
    HistoryLengthCriterion,
    RecentCommitCriterion,
    ReviewedVolumeCriterion,
    WindowPullRequestsCriterion,
)
from revarq.domain.criteria.funnel_evidence import FunnelEvidence
from revarq.domain.criteria.funnel_merge import MergeMethodCriterion
from revarq.domain.criteria.funnel_review import (
    BotShareFunnelCriterion,
    CommitsWithoutPullRequestCriterion,
    HumanReviewShareCriterion,
    InlineCommentShareCriterion,
)
from revarq.domain.criteria.funnel_thresholds import FunnelThresholds
from revarq.domain.criteria.funnel_universe import (
    DisjointFromUsedCriterion,
    NotDerivedCriterion,
    NotListOrDocsCriterion,
    OpenLicenseCriterion,
    PrimaryLanguageShareCriterion,
    SelfContainedCriterion,
)
from revarq.domain.errors import ContractViolation
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_funnel_evidence import (
    NOW,
    FakeFunnelEvidence,
    passing_commits,
    passing_measures,
    passing_metadata,
)

_T = FunnelThresholds()


def _passes(criterion: Criterion[FunnelEvidence], evidence: FakeFunnelEvidence) -> bool:
    return criterion.evaluate(evidence).passed


def _with_metadata(**overrides: Any) -> FakeFunnelEvidence:
    return FakeFunnelEvidence(repository_metadata=passing_metadata(**overrides))


def _with_measures(**overrides: Any) -> FakeFunnelEvidence:
    return FakeFunnelEvidence(funnel=passing_measures(**overrides))


def test_codes_are_unique_and_documented() -> None:
    criteria: list[Criterion[FunnelEvidence]] = [
        DisjointFromUsedCriterion(),
        NotDerivedCriterion(),
        PrimaryLanguageShareCriterion(_T),
        NotListOrDocsCriterion(_T),
        OpenLicenseCriterion(),
        SelfContainedCriterion(_T),
        HistoryLengthCriterion(_T),
        RecentCommitCriterion(_T),
        WindowPullRequestsCriterion(_T),
        ReviewedVolumeCriterion(_T),
        HumanReviewShareCriterion(_T),
        BotShareFunnelCriterion(_T),
        CommitsWithoutPullRequestCriterion(_T),
        InlineCommentShareCriterion(_T),
        MergeMethodCriterion(_T),
    ]
    codes = [criterion.code for criterion in criteria]
    assert len(set(codes)) == len(codes) == 15


def test_everything_passes_with_the_default_evidence() -> None:
    evidence = FakeFunnelEvidence()
    assert _passes(DisjointFromUsedCriterion(), evidence)
    assert _passes(NotDerivedCriterion(), evidence)
    assert _passes(PrimaryLanguageShareCriterion(_T), evidence)
    assert _passes(NotListOrDocsCriterion(_T), evidence)
    assert _passes(OpenLicenseCriterion(), evidence)
    assert _passes(SelfContainedCriterion(_T), evidence)
    assert _passes(HistoryLengthCriterion(_T), evidence)
    assert _passes(RecentCommitCriterion(_T), evidence)
    assert _passes(WindowPullRequestsCriterion(_T), evidence)
    assert _passes(ReviewedVolumeCriterion(_T), evidence)
    assert _passes(HumanReviewShareCriterion(_T), evidence)
    assert _passes(BotShareFunnelCriterion(_T), evidence)
    assert _passes(CommitsWithoutPullRequestCriterion(_T), evidence)
    assert _passes(InlineCommentShareCriterion(_T), evidence)
    assert _passes(MergeMethodCriterion(_T), evidence)


@pytest.mark.parametrize(("share", "expected"), [(0.70, True), (0.6999, False), (1.0, True)])
def test_u1_language_share_edge(share: float, expected: bool) -> None:
    evidence = _with_metadata(primary_language_share=share)
    assert _passes(PrimaryLanguageShareCriterion(_T), evidence) is expected


def test_u1_unknown_share_fails_with_a_value() -> None:
    result = PrimaryLanguageShareCriterion(_T).evaluate(_with_metadata(primary_language_share=None))
    assert result.passed is False
    assert result.value == "unknown"


@pytest.mark.parametrize("flag", ["is_fork", "is_mirror", "is_archived"])
def test_u2_rejects_each_derived_flag(flag: str) -> None:
    result = NotDerivedCriterion().evaluate(_with_metadata(**{flag: True}))
    assert result.passed is False
    assert result.value == flag.removeprefix("is_")


@pytest.mark.parametrize(
    ("name", "description", "topics", "expected"),
    [
        ("awesome-python", "", (), False),
        ("tool", "A curated list of tools", (), False),
        ("tool", "", ("tutorial",), False),
        ("tool", "A database toolkit", ("data",), True),
        ("listing", "", (), True),
        ("docs", "", (), False),
    ],
)
def test_u3_excluded_words_match_whole_tokens(
    name: str, description: str, topics: tuple[str, ...], expected: bool
) -> None:
    evidence = _with_metadata(repo_id=RepoId("acme", name), description=description, topics=topics)
    assert _passes(NotListOrDocsCriterion(_T), evidence) is expected


def test_u3_uses_the_configured_words() -> None:
    thresholds = FunnelThresholds(excluded_words=("http",))
    assert not _passes(NotListOrDocsCriterion(thresholds), FakeFunnelEvidence())


@pytest.mark.parametrize(
    ("spdx", "expected"),
    [("MIT", True), (None, False), ("", False), ("NOASSERTION", False), ("other", False)],
)
def test_u4_license(spdx: str | None, expected: bool) -> None:
    assert _passes(OpenLicenseCriterion(), _with_metadata(license_spdx=spdx)) is expected


def test_u5_disjoint_from_the_used_repositories() -> None:
    assert not _passes(DisjointFromUsedCriterion(), FakeFunnelEvidence(excluded=True))


@pytest.mark.parametrize(
    ("gitmodules", "ratio", "expected"),
    [(True, 0.31, False), (True, 0.30, True), (False, 0.9, True), (True, 0.0, True)],
)
def test_u6_gitmodules_with_vendored_code(gitmodules: bool, ratio: float, expected: bool) -> None:
    evidence = _with_metadata(has_gitmodules=gitmodules, vendored_ratio=ratio)
    assert _passes(SelfContainedCriterion(_T), evidence) is expected


@pytest.mark.parametrize(
    ("created", "expected"),
    [
        (datetime(2023, 1, 1, tzinfo=UTC), True),  # exatamente 36 meses (1096 dias / 30,4375)
        (datetime(2023, 1, 3, tzinfo=UTC), False),
        (None, False),
    ],
)
def test_a1_history_edge(created: datetime | None, expected: bool) -> None:
    evidence = _with_metadata(created_at=created)
    assert _passes(HistoryLengthCriterion(_T), evidence) is expected


@pytest.mark.parametrize(
    ("last_commit", "expected"),
    [
        (datetime(2025, 7, 3, tzinfo=UTC), True),  # 182 dias
        (datetime(2025, 7, 1, tzinfo=UTC), False),  # 184 dias
        (datetime(2026, 1, 1, tzinfo=UTC), True),
    ],
)
def test_a2_recent_commit_edge(last_commit: datetime, expected: bool) -> None:
    evidence = _with_metadata(last_commit_at=last_commit)
    assert evidence.now() == NOW
    assert _passes(RecentCommitCriterion(_T), evidence) is expected


@pytest.mark.parametrize(
    ("count", "expected"),
    [(999, False), (1000, True), (8000, True), (8001, False)],
)
def test_a3_window_prs_range_edge(count: int, expected: bool) -> None:
    assert (
        _passes(WindowPullRequestsCriterion(_T), FakeFunnelEvidence(window_prs=count)) is expected
    )


def test_a3_does_not_download_the_pull_requests() -> None:
    evidence = FakeFunnelEvidence(window_prs=10)
    WindowPullRequestsCriterion(_T).evaluate(evidence)
    assert "measures" not in evidence.calls


@pytest.mark.parametrize(
    ("median", "low", "expected"),
    [(20.0, 2, True), (19.99, 0, False), (60.0, 3, False), (60.0, 2, True)],
)
def test_a4_reviewed_volume_edge(median: float, low: int, expected: bool) -> None:
    # 2/24 = 0,0833 <= 0,10; 3/24 = 0,125 > 0,10
    evidence = _with_measures(median_reviewed_per_window=median, low_windows=low)
    assert _passes(ReviewedVolumeCriterion(_T), evidence) is expected


@pytest.mark.parametrize(("reviewed", "expected"), [(600, True), (599, False), (1000, True)])
def test_r1_human_review_edge(reviewed: int, expected: bool) -> None:
    evidence = _with_measures(
        human_authored_prs=1000, human_reviewed_prs=reviewed, inline_commented_prs=0
    )
    assert _passes(HumanReviewShareCriterion(_T), evidence) is expected


@pytest.mark.parametrize(("bots", "expected"), [(199, True), (200, False), (0, True)])
def test_r2_bots_are_strictly_below_the_limit(bots: int, expected: bool) -> None:
    evidence = _with_measures(
        merged_prs=1000,
        human_authored_prs=800,
        human_reviewed_prs=0,
        inline_commented_prs=0,
        bot_prs=bots,
    )
    assert _passes(BotShareFunnelCriterion(_T), evidence) is expected


@pytest.mark.parametrize(("without", "expected"), [(299, True), (300, False)])
def test_r3_commits_without_pr_are_strictly_below_the_limit(without: int, expected: bool) -> None:
    evidence = FakeFunnelEvidence(commits=passing_commits(total=1000, without_pull_request=without))
    assert _passes(CommitsWithoutPullRequestCriterion(_T), evidence) is expected


@pytest.mark.parametrize(
    ("inline", "expected"), [(199, False), (200, True), (800, True), (801, False)]
)
def test_r4_inline_share_band_edge(inline: int, expected: bool) -> None:
    evidence = _with_measures(human_reviewed_prs=1000, inline_commented_prs=inline)
    assert _passes(InlineCommentShareCriterion(_T), evidence) is expected


@pytest.mark.parametrize(("conforming", "expected"), [(800, True), (799, False)])
def test_m1_merge_or_squash_share_edge(conforming: int, expected: bool) -> None:
    evidence = _with_measures(
        merged_prs=1000, merge_count=conforming, squash_count=0, unknown_count=1000 - conforming
    )
    assert _passes(MergeMethodCriterion(_T), evidence) is expected


def test_failure_reports_value_and_threshold() -> None:
    evidence = FakeFunnelEvidence(commits=passing_commits(total=1000, without_pull_request=400))
    result = CommitsWithoutPullRequestCriterion(_T).evaluate(evidence)
    assert (result.value, result.threshold) == ("0.4", "< 0.3")


def test_zero_denominators_give_zero_ratios_and_fail_the_review_rules() -> None:
    measures = passing_measures(
        merged_prs=0,
        human_authored_prs=0,
        human_reviewed_prs=0,
        bot_prs=0,
        inline_commented_prs=0,
        merge_count=0,
        squash_count=0,
        unknown_count=0,
    )
    assert measures.human_review_ratio == 0.0
    assert not _passes(HumanReviewShareCriterion(_T), FakeFunnelEvidence(funnel=measures))


def test_measures_reject_inconsistent_counts() -> None:
    with pytest.raises(ContractViolation):
        passing_measures(human_reviewed_prs=1900)
    with pytest.raises(ContractViolation):
        passing_commits(without_pull_request=3000)


def test_thresholds_validate_their_ranges() -> None:
    with pytest.raises(ContractViolation):
        FunnelThresholds(max_bot_ratio=1.5)
    with pytest.raises(ContractViolation):
        FunnelThresholds(min_window_prs=9000)
    with pytest.raises(ContractViolation):
        FunnelThresholds(min_inline_ratio=0.9)
