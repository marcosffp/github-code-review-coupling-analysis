from datetime import timedelta

import pytest

from revarq.application.selection.github_evidence import GitHubEvidence
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.eligibility.author_is_human import AuthorIsHuman
from revarq.domain.eligibility.has_human_reviewer import HasHumanReviewer
from revarq.domain.eligibility.merged_into_branch import MergedIntoBranch
from revarq.domain.eligibility.pull_request_eligibility import PullRequestEligibility
from revarq.domain.eligibility.touches_production_code import TouchesProductionCode
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import production_files_for
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from tests.fakes.builders import account, conversation_comment, pull_request
from tests.fakes.fake_clock import FakeClock
from tests.fakes.fake_github import FakePullRequestSource
from tests.fakes.scenario import NOW, Scenario


def _eligibility(scenario: Scenario, bots: BotDetector) -> PullRequestEligibility:
    return PullRequestEligibility(
        [
            MergedIntoBranch(scenario.branch),
            AuthorIsHuman(bots),
            HasHumanReviewer(bots),
            TouchesProductionCode(production_files_for(Language.PYTHON)),
        ]
    )


def _evidence(scenario: Scenario, source: FakePullRequestSource | None = None) -> GitHubEvidence:
    bots = BotDetector()
    return GitHubEvidence(
        repo=scenario.repo_id,
        info=scenario.info,
        releases=scenario.releases,
        pull_requests=source or scenario.pr_source,
        clock=FakeClock(NOW),
        bots=bots,
        tag_policy=StableTagPolicy(),
        release_count=6,
        eligibility=_eligibility(scenario, bots),
        thresholds=AcceptanceThresholds(),
    )


def test_metadata_and_now() -> None:
    scenario = Scenario()
    evidence = _evidence(scenario)

    assert evidence.metadata() == scenario.metadata
    assert evidence.now() == NOW


def test_stable_release_count_ignores_pre_releases() -> None:
    assert _evidence(Scenario()).stable_release_count() == 6


def test_merged_prs_in_the_last_24_months_come_from_the_info_source() -> None:
    assert _evidence(Scenario(merged_prs_24m=321)).merged_prs_last_24_months() == 321


def test_distinct_human_reviewers_exclude_bots_and_authors() -> None:
    assert _evidence(Scenario(reviewers=7)).distinct_human_reviewers() == 7


def test_reviewed_ratio_counts_only_prs_with_human_discussion() -> None:
    evidence = _evidence(Scenario(unreviewed_prs=5, bot_prs=0))

    assert evidence.reviewed_ratio() == pytest.approx(31 / 36)


def test_bot_ratio_is_the_share_of_bot_authored_prs() -> None:
    assert _evidence(Scenario(bot_prs=5)).bot_ratio() == pytest.approx(5 / 36)


def test_merged_at_ratio_is_one_by_construction() -> None:
    assert _evidence(Scenario()).merged_at_ratio() == 1.0


def test_eligible_prs_per_window_lists_every_window_including_empty_ones() -> None:
    evidence = _evidence(Scenario(window_counts=(6, 0, 3, 0, 1)))

    assert evidence.eligible_prs_per_window() == {
        WindowIndex(1): 6,
        WindowIndex(2): 0,
        WindowIndex(3): 3,
        WindowIndex(4): 0,
        WindowIndex(5): 1,
    }


def test_no_prs_in_the_windows_make_every_ratio_zero() -> None:
    scenario = Scenario()
    empty = _evidence(scenario, FakePullRequestSource({scenario.repo_id: []}))

    assert (empty.reviewed_ratio(), empty.bot_ratio(), empty.merged_at_ratio()) == (0.0, 0.0, 0.0)
    assert empty.distinct_human_reviewers() == 0


def _discussed_by(number: int, login: str) -> PullRequest:
    at = NOW - timedelta(days=400)
    return pull_request(
        number=number,
        author=account("dev-ana"),
        created_at=at - timedelta(days=1),
        merged_at=at + timedelta(hours=number),
        reviews=(),
        review_comments=(),
        conversation_comments=(conversation_comment(login, at),),
    )


def test_conversation_comment_of_a_human_who_is_not_the_author_counts_as_review() -> None:
    scenario = Scenario()
    prs = [
        _discussed_by(1, "someone-else"),
        _discussed_by(2, "DEV-ANA"),
        _discussed_by(3, "ci[bot]"),
    ]

    evidence = _evidence(scenario, FakePullRequestSource({scenario.repo_id: prs}))

    assert evidence.reviewed_ratio() == pytest.approx(1 / 3)


def test_each_source_is_called_once_however_many_methods_ask() -> None:
    scenario = Scenario()
    evidence = _evidence(scenario)

    for _ in range(2):
        evidence.metadata()
        evidence.now()
        evidence.stable_release_count()
        evidence.merged_prs_last_24_months()
        evidence.distinct_human_reviewers()
        evidence.reviewed_ratio()
        evidence.bot_ratio()
        evidence.eligible_prs_per_window()
        evidence.merged_at_ratio()

    assert scenario.releases.calls == 1
    assert scenario.pr_source.calls == 1
    assert scenario.info.calls == 2  # metadados e contagem dos 24 meses, uma vez cada


def test_nothing_is_fetched_until_a_method_asks() -> None:
    scenario = Scenario()
    evidence = _evidence(scenario)

    evidence.metadata()

    assert scenario.releases.calls == 0
    assert scenario.pr_source.calls == 0


def test_fewer_releases_than_needed_fail_the_window_methods_but_not_c5() -> None:
    scenario = Scenario(stable_tags=5)
    evidence = _evidence(scenario)

    assert evidence.stable_release_count() == 5
    for method in (
        evidence.distinct_human_reviewers,
        evidence.reviewed_ratio,
        evidence.bot_ratio,
        evidence.eligible_prs_per_window,
        evidence.merged_at_ratio,
    ):
        with pytest.raises(ContractViolation, match="5 stable releases"):
            method()
    assert scenario.pr_source.calls == 0


@pytest.mark.parametrize("method", ["module_count", "extractor_succeeds"])
def test_code_evidence_is_not_available_during_selection(method: str) -> None:
    with pytest.raises(ContractViolation, match="not available during selection"):
        getattr(_evidence(Scenario()), method)()
