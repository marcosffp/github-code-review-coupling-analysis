"""O cenário padrão passa em C1 a C10, e cada parâmetro quebra o critério esperado.

``ScenarioEvidence`` é uma evidência só de teste: calcula as entradas dos critérios a partir
dos fakes do cenário, sem passar pela rede.
"""

from collections import Counter
from collections.abc import Mapping
from datetime import datetime, timedelta
from functools import cached_property
from typing import Any

import pytest

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.c01_language import LanguageCriterion
from revarq.domain.criteria.c02_software_project import SoftwareProjectCriterion
from revarq.domain.criteria.c03_large import LargeRepositoryCriterion
from revarq.domain.criteria.c04_active import ActiveRepositoryCriterion
from revarq.domain.criteria.c05_releases import StableReleasesCriterion
from revarq.domain.criteria.c06_reviewers import DistinctReviewersCriterion
from revarq.domain.criteria.c07_real_review import RealReviewCriterion
from revarq.domain.criteria.c08_bots import BotShareCriterion
from revarq.domain.criteria.c09_enough_prs import EnoughPullRequestsCriterion
from revarq.domain.criteria.c10_merged_at import MergedAtCoverageCriterion
from revarq.domain.criteria.criteria_evaluator import CriteriaEvaluator, CriteriaOutcome
from revarq.domain.criteria.criterion import RepositoryCriterion
from revarq.domain.criteria.repository_evidence import RepositoryEvidence
from revarq.domain.eligibility.author_is_human import AuthorIsHuman
from revarq.domain.eligibility.has_human_reviewer import HasHumanReviewer
from revarq.domain.eligibility.merged_into_branch import MergedIntoBranch
from revarq.domain.eligibility.pull_request_eligibility import PullRequestEligibility
from revarq.domain.eligibility.touches_production_code import TouchesProductionCode
from revarq.domain.models.language import Language
from revarq.domain.models.pull_request import PullRequest
from revarq.domain.models.repository_metadata import RepositoryMetadata
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.review_activity.reviewers import human_reviewer_logins
from revarq.domain.rules.bot_detector import BotDetector
from revarq.domain.rules.production_files import production_files_for
from revarq.domain.rules.release_selector import ReleaseSelector
from revarq.domain.rules.stable_tag_policy import StableTagPolicy
from revarq.domain.rules.window_assigner import WindowAssigner
from revarq.ports.dependency_extractor import DependencyExtractor
from revarq.ports.module_layout_detector import ModuleLayoutDetector
from revarq.ports.pull_request_source import PullRequestSource
from revarq.ports.release_source import ReleaseSource
from revarq.ports.repository_checkout import RepositoryCheckout
from revarq.ports.repository_info import RepositoryInfoSource
from revarq.ports.repository_search import RepositorySearch
from tests.fakes.scenario import MODULES, WINDOWS, Scenario

_RELEASES = 6
_MONTHS_24_IN_DAYS = 730


class ScenarioEvidence:
    """Memoiza cada consulta, como exige o contrato de ``RepositoryEvidence``."""

    def __init__(self, scenario: Scenario) -> None:
        self._scenario = scenario
        self._bots = BotDetector()

    def metadata(self) -> RepositoryMetadata:
        return self._scenario.info.metadata(self._scenario.repo_id)

    def now(self) -> datetime:
        return self._scenario.now

    def stable_release_count(self) -> int:
        policy = StableTagPolicy()
        return sum(policy.is_stable(tag.name) for tag in self._tags)

    def merged_prs_last_24_months(self) -> int:
        since = self._scenario.now - timedelta(days=_MONTHS_24_IN_DAYS)
        return self._scenario.info.merged_pull_request_count(self._scenario.repo_id, since)

    def distinct_human_reviewers(self) -> int:
        logins: set[str] = set()
        for pr in self._window_prs:
            logins |= human_reviewer_logins(pr, self._bots)
        return len(logins)

    def reviewed_ratio(self) -> float:
        return self._ratio(sum(self._has_human_discussion(pr) for pr in self._window_prs))

    def bot_ratio(self) -> float:
        return self._ratio(sum(self._bots.is_bot(pr.author) for pr in self._window_prs))

    def eligible_prs_per_window(self) -> Mapping[WindowIndex, int]:
        eligibility = self._eligibility()
        counts = Counter(
            self._assigner.window_of(pr.merged_at)
            for pr in self._window_prs
            if pr.merged_at is not None and eligibility.is_eligible(pr)
        )
        return {window: counts[window] for window in self._assigner.windows}

    def merged_at_ratio(self) -> float:
        """Sobre os PRs das janelas; o GitHub só os devolve com ``merged_at``, então é 1.0."""
        return self._ratio(sum(pr.merged_at is not None for pr in self._window_prs))

    def module_count(self) -> int:
        return len(self._scenario.layout.modules)

    def extractor_succeeds(self) -> bool:
        return True

    @cached_property
    def _tags(self) -> tuple[Any, ...]:
        return self._scenario.releases.tags(self._scenario.repo_id)

    @cached_property
    def _releases(self) -> Any:
        selector = ReleaseSelector(StableTagPolicy(), _RELEASES)
        return selector.select(self._scenario.repo_id, self._tags)

    @cached_property
    def _assigner(self) -> WindowAssigner:
        return WindowAssigner(self._releases)

    @cached_property
    def _window_prs(self) -> tuple[PullRequest, ...]:
        start, end = self._releases[0].release_date, self._releases[-1].release_date
        source = self._scenario.pr_source
        return source.merged_between(self._scenario.repo_id, self._scenario.branch, start, end)

    def _ratio(self, count: int) -> float:
        return count / len(self._window_prs) if self._window_prs else 0.0

    def _has_human_discussion(self, pr: PullRequest) -> bool:
        authors = [review.author for review in pr.reviews]
        authors += [comment.author for comment in pr.review_comments]
        authors += [comment.author for comment in pr.conversation_comments]
        pr_author = pr.author.login if pr.author is not None else None
        return any(
            self._bots.is_human(author) and author is not None and author.login != pr_author
            for author in authors
        )

    def _eligibility(self) -> PullRequestEligibility:
        return PullRequestEligibility(
            [
                MergedIntoBranch(self._scenario.branch),
                AuthorIsHuman(self._bots),
                HasHumanReviewer(self._bots),
                TouchesProductionCode(production_files_for(Language.PYTHON)),
            ]
        )


def _criteria() -> list[RepositoryCriterion]:
    thresholds = AcceptanceThresholds()
    return [
        LanguageCriterion(Language.PYTHON),
        SoftwareProjectCriterion(),
        LargeRepositoryCriterion(thresholds),
        ActiveRepositoryCriterion(thresholds),
        StableReleasesCriterion(thresholds),
        DistinctReviewersCriterion(thresholds),
        RealReviewCriterion(thresholds),
        BotShareCriterion(thresholds),
        EnoughPullRequestsCriterion(thresholds),
        MergedAtCoverageCriterion(thresholds),
    ]


def _evaluator() -> CriteriaEvaluator[RepositoryEvidence]:
    return CriteriaEvaluator(_criteria())


def _evaluate(scenario: Scenario) -> CriteriaOutcome:
    evidence: RepositoryEvidence = ScenarioEvidence(scenario)
    return _evaluator().evaluate(evidence)


def test_default_scenario_passes_all_ten_criteria() -> None:
    outcome = _evaluate(Scenario())

    assert outcome.passed
    assert [result.code for result in outcome.results] == [f"C{n}" for n in range(1, 11)]


_BREAKS = [
    ("C1", {"language": "Cobol"}),
    ("C2", {"has_build_manifest": False}),
    ("C3", {"stars": 10}),
    ("C3", {"merged_pr_total": 100}),
    ("C4", {"last_commit_days_ago": 400}),
    ("C4", {"merged_prs_24m": 10}),
    ("C6", {"reviewers": 4}),
    ("C7", {"unreviewed_prs": 40}),
    ("C8", {"bot_prs": 40}),
    ("C9", {"window_counts": (6, 6, 6, 6, 1)}),
]


def _failed_without_short_circuit(scenario: Scenario) -> set[str]:
    evidence: RepositoryEvidence = ScenarioEvidence(scenario)
    return {
        result.code
        for criterion in _criteria()
        if not (result := criterion.evaluate(evidence)).passed
    }


@pytest.mark.parametrize(("code", "overrides"), _BREAKS)
def test_each_break_parameter_fails_exactly_its_target_criterion(
    code: str, overrides: dict[str, Any]
) -> None:
    assert _failed_without_short_circuit(Scenario(**overrides)) == {code}


def test_fewer_stable_releases_fail_c5_and_necessarily_c9() -> None:
    # Com 5 releases estáveis sobram 4 janelas, e a janela W5 ausente reprova o C9.
    assert _failed_without_short_circuit(Scenario(stable_tags=5)) == {"C5", "C9"}


@pytest.mark.parametrize(
    "overrides",
    [
        {"window_counts": (6, 6, 6, 6)},
        {"window_counts": (6, 6, 6, 6, -1)},
        {"window_counts": (6, 6, 6, 6, 58)},
        {"bot_prs": 300},
        {"unreviewed_prs": 300},
        {"bot_prs": -1},
        {"reviewers": 0},
    ],
)
def test_counts_the_scenario_cannot_hold_are_rejected(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="scenario"):
        Scenario(**overrides)


def test_scenario_is_deterministic() -> None:
    first, second = Scenario(), Scenario()

    assert first.tags == second.tags
    assert first.pull_requests == second.pull_requests
    assert first.edges_by_sha == second.edges_by_sha


def test_tags_have_six_increasing_stable_ones_and_some_pre_releases() -> None:
    scenario = Scenario()
    policy = StableTagPolicy()

    stable = [tag for tag in scenario.tags if policy.is_stable(tag.name)]

    assert len(stable) == 6
    assert len(scenario.tags) > 6
    dates = [tag.committed_at for tag in sorted(stable, key=lambda tag: tag.name)]
    assert dates == sorted(dates)
    assert len(set(dates)) == 6


def test_pull_requests_are_spread_over_five_windows_and_some_fall_outside() -> None:
    scenario = Scenario()
    evidence = ScenarioEvidence(scenario)
    assigner = WindowAssigner(
        ReleaseSelector(StableTagPolicy(), 6).select(scenario.repo_id, scenario.tags)
    )

    windows = Counter(
        assigner.window_of(pr.merged_at) for pr in scenario.pull_requests if pr.merged_at
    )

    in_windows = {window: count for window, count in windows.items() if window is not None}
    assert set(in_windows) == {WindowIndex(number) for number in range(1, WINDOWS + 1)}
    assert sum(in_windows.values()) == 35
    assert windows[None] == 4
    assert evidence.eligible_prs_per_window() == {
        WindowIndex(number): 6 for number in range(1, WINDOWS + 1)
    }


def test_one_pr_touches_only_test_files_and_one_is_merged_exactly_at_r0() -> None:
    scenario = Scenario()
    production = TouchesProductionCode(production_files_for(Language.PYTHON))
    releases = ReleaseSelector(StableTagPolicy(), 6).select(scenario.repo_id, scenario.tags)
    r0 = releases[0].release_date

    tests_only = [pr for pr in scenario.pull_requests if not production.accepts(pr)]
    at_r0 = [pr for pr in scenario.pull_requests if pr.merged_at == r0]

    assert len(tests_only) == 1
    assert all(file.path.startswith("tests/") for file in tests_only[0].files)
    assert len(at_r0) == 1
    assert WindowAssigner(releases).window_of(r0) is None


def test_bots_are_a_minority_and_human_reviewers_are_not_the_authors() -> None:
    scenario = Scenario()
    bots = BotDetector()
    prs = scenario.pull_requests

    bot_authored = [pr for pr in prs if bots.is_bot(pr.author)]
    authors = {pr.author.login for pr in prs if pr.author is not None and bots.is_human(pr.author)}
    reviewers = set().union(*(human_reviewer_logins(pr, bots) for pr in prs))

    assert 0 < len(bot_authored) < len(prs) / 2
    assert len(reviewers) == 6
    assert reviewers.isdisjoint(authors)


def test_pull_requests_touch_production_and_test_files() -> None:
    paths = [file.path for pr in Scenario().pull_requests for file in pr.files]
    production = production_files_for(Language.PYTHON)

    assert any(production.is_production(path) for path in paths)
    assert any(not production.is_production(path) for path in paths)


def test_fakes_are_filled_and_conform_to_their_ports() -> None:
    scenario = Scenario()
    search: RepositorySearch = scenario.search
    info: RepositoryInfoSource = scenario.info
    releases: ReleaseSource = scenario.releases
    prs: PullRequestSource = scenario.pr_source
    checkout: RepositoryCheckout = scenario.checkout
    extractor: DependencyExtractor = scenario.extractor
    detector: ModuleLayoutDetector = scenario.detector

    assert search.search(Language.PYTHON, 1000, 10) == (scenario.repo_id,)
    assert info.metadata(scenario.repo_id) == scenario.metadata
    assert releases.tags(scenario.repo_id) == tuple(scenario.tags)
    assert len(prs.merged_between(scenario.repo_id, "main", *_whole_range(scenario))) == 39
    pr = scenario.pull_requests[0]
    assert pr.parent_sha is not None
    root = checkout.checkout(scenario.repo_id, pr.parent_sha)
    files = checkout.tracked_files(root)
    assert extractor.extract(root, files).edges == scenario.edges_by_sha[pr.parent_sha]
    assert len(detector.detect(root, files).modules) == len(MODULES) == 5


def _whole_range(scenario: Scenario) -> tuple[datetime, datetime]:
    moments = [pr.merged_at for pr in scenario.pull_requests if pr.merged_at is not None]
    return min(moments) - timedelta(days=1), max(moments)


def test_every_pull_request_and_release_sha_has_files_and_edges() -> None:
    scenario = Scenario()
    shas = {tag.commit_sha for tag in scenario.tags}
    for pr in scenario.pull_requests:
        assert pr.parent_sha is not None
        assert pr.merge_commit_sha is not None
        shas |= {pr.parent_sha, pr.merge_commit_sha}

    assert shas <= set(scenario.edges_by_sha)
    root = scenario.checkout.checkout(scenario.repo_id, next(iter(shas)))
    assert scenario.checkout.tracked_files(root)
