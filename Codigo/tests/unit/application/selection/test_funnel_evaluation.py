from revarq.application.selection.funnel_criteria import funnel_criteria
from revarq.application.selection.funnel_evaluation import evaluate_funnel
from revarq.domain.criteria.funnel_thresholds import FunnelThresholds
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from tests.fakes.fake_funnel_evidence import (
    FakeFunnelEvidence,
    passing_measures,
    passing_metadata,
)

_REPO = RepoId("psf", "requests")
_CRITERIA = funnel_criteria(FunnelThresholds())


def _evaluate(evidence: FakeFunnelEvidence):  # type: ignore[no-untyped-def]
    return evaluate_funnel(_REPO, Language.PYTHON, evidence, _CRITERIA)


def test_an_accepted_candidate_records_every_count() -> None:
    result = _evaluate(FakeFunnelEvidence())

    assert result.failure is None
    assert result.candidate.accepted is True
    assert result.funnel.window_prs == 2000
    assert result.funnel.merged_prs == 2000
    assert result.funnel.median_reviewed_per_window == 60.0
    assert result.candidate.merged_pr_total == 2000


def test_a_candidate_rejected_by_a_late_rule_still_records_every_count() -> None:
    evidence = FakeFunnelEvidence(funnel=passing_measures(bot_prs=900, merge_count=1500))

    result = _evaluate(evidence)

    assert result.candidate.failed_criterion == "R2"
    assert result.failure is not None
    assert (result.failure.value, result.failure.threshold) == ("0.45", "< 0.2")
    assert result.funnel.bot_prs == 900
    assert result.funnel.window_prs == 2000


def test_a_cheap_rejection_never_downloads_the_pull_requests() -> None:
    evidence = FakeFunnelEvidence(repository_metadata=passing_metadata(license_spdx=None))

    result = _evaluate(evidence)

    assert result.candidate.failed_criterion == "U4"
    assert "measures" not in evidence.calls
    assert "window_pr_count" not in evidence.calls
    assert result.funnel.window_prs is None
    assert result.funnel.merged_prs is None
    assert result.candidate.merged_pr_total is None


def test_a_count_rejection_records_the_cheap_count_only() -> None:
    result = _evaluate(FakeFunnelEvidence(window_prs=50))

    assert result.candidate.failed_criterion == "A3"
    assert result.funnel.window_prs == 50
    assert result.funnel.merged_prs is None


def test_the_first_failing_rule_in_order_wins() -> None:
    evidence = FakeFunnelEvidence(excluded=True, window_prs=1)

    assert _evaluate(evidence).candidate.failed_criterion == "U5"


def test_the_order_runs_metadata_rules_before_counts_and_counts_before_measures() -> None:
    codes = [criterion.code for criterion in _CRITERIA]

    assert codes == [
        "U5", "U2", "U1", "U3", "U4", "U6", "A1", "A2", "A3",
        "A4", "R1", "R2", "R3", "R4", "M1",
    ]  # fmt: skip
