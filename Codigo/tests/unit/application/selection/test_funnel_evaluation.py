from revarq.application.selection.funnel_criteria import funnel_criteria
from revarq.application.selection.funnel_evaluation import evaluate_funnel
from revarq.domain.criteria.funnel_thresholds import FunnelThresholds
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.structure_measures import StructureAssessment
from tests.fakes.fake_funnel_evidence import (
    FakeFunnelEvidence,
    passing_measures,
    passing_metadata,
)
from tests.fakes.structure_builders import structure_measures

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
    assert "pr_measures" not in evidence.calls
    assert "commit_counts" not in evidence.calls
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


def test_the_order_runs_metadata_then_counts_then_measures_and_the_structure_last() -> None:
    codes = [criterion.code for criterion in _CRITERIA]

    assert codes == [
        "U5", "U2", "U1", "U3", "U4", "U6", "A1", "A2", "A3",
        "A4", "R1", "R2", "R4", "M1", "R3", "estrutura",
    ]  # fmt: skip


def test_an_accepted_candidate_records_its_structure_measures() -> None:
    evidence = FakeFunnelEvidence()

    result = _evaluate(evidence)

    assert result.failure is None
    assert result.structure is not None
    assert (result.structure.passed, result.structure.module_count) == (True, 10)


def test_a_candidate_that_fails_only_the_structure_is_rejected_with_value_and_threshold() -> None:
    measures = structure_measures(module_count=3, retained_modules=3)
    evidence = FakeFunnelEvidence(assessment=StructureAssessment(measures))

    result = _evaluate(evidence)

    assert result.candidate.failed_criterion == "estrutura"
    assert result.failure is not None
    assert (result.failure.value, result.failure.threshold) == ("3", ">= 8")
    assert result.structure is not None
    assert (result.structure.passed, result.structure.module_count) == (False, 3)
    assert result.funnel.merged_prs == 2000  # as contagens do funil continuam gravadas


def test_a_candidate_that_could_not_be_measured_is_rejected_with_the_failure() -> None:
    evidence = FakeFunnelEvidence(assessment=StructureAssessment(None, "clone failed"))

    result = _evaluate(evidence)

    assert result.candidate.failed_criterion == "estrutura"
    assert result.structure is not None
    assert (result.structure.passed, result.structure.detail) == (
        False,
        "extraction failed: clone failed",
    )


def test_a_candidate_rejected_before_the_structure_never_clones_or_records_it() -> None:
    evidence = FakeFunnelEvidence(funnel=passing_measures(bot_prs=900))

    result = _evaluate(evidence)

    assert result.candidate.failed_criterion == "R2"
    assert "structure" not in evidence.calls
    assert result.structure is None
