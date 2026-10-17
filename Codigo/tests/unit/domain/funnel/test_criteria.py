import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.criteria import (
    ExtractionCoverage,
    evaluate_a1,
    evaluate_a2,
    evaluate_a3,
    evaluate_s1,
    evaluate_s2,
    evaluate_t6,
)
from revarq.domain.funnel.states import CriterionState, Rq
from revarq.domain.funnel.thresholds import FunnelV13Thresholds

T = FunnelV13Thresholds()


@pytest.mark.parametrize(("count", "state"), [(19, "REPROVA"), (20, "PASSA")])
def test_t6_boundary(count: int, state: str) -> None:
    assert evaluate_t6(count, T).state == state


def test_t6_search_failure_is_falha_never_reprova() -> None:
    assert evaluate_t6(None, T, failed=True).state is CriterionState.FALHA
    assert evaluate_t6(None, T).state is CriterionState.INDETERMINADO


@pytest.mark.parametrize(
    ("rq", "count", "state"),
    [
        (Rq.RQ1, 20, "PASSA"),
        (Rq.RQ1, 19, "REPROVA"),
        (Rq.RQ2, 29, "REPROVA"),
        (Rq.RQ3, 30, "PASSA"),
        (Rq.RQ4, 29, "REPROVA"),
    ],
)
def test_a1_depends_on_rq(rq: Rq, count: int, state: str) -> None:
    assert evaluate_a1(rq, count, T).state == state


def test_a3_threshold_and_unmeasurable() -> None:
    assert evaluate_a3(95, 100, T).state is CriterionState.PASSA
    assert evaluate_a3(94, 100, T).state is CriterionState.REPROVA
    assert evaluate_a3(0, 0, T).state is CriterionState.INDETERMINADO


def test_s1_rq2_counts_modules_with_instability() -> None:
    assert evaluate_s1(Rq.RQ2, 8, None, T).state is CriterionState.PASSA
    assert evaluate_s1(Rq.RQ2, 7, None, T).state is CriterionState.REPROVA


def test_s1_rq3_needs_modules_and_edges() -> None:
    assert evaluate_s1(Rq.RQ3, 3, 10, T).state is CriterionState.PASSA
    assert evaluate_s1(Rq.RQ3, 2, 50, T).state is CriterionState.REPROVA
    assert evaluate_s1(Rq.RQ4, 3, 9, T).state is CriterionState.REPROVA
    assert evaluate_s1(Rq.RQ3, 3, None, T).state is CriterionState.INDETERMINADO


def test_s2_needs_both_parse_and_resolution() -> None:
    assert evaluate_s2(ExtractionCoverage(100, 90, 100, 50), T).state is CriterionState.PASSA
    assert evaluate_s2(ExtractionCoverage(100, 89, 100, 0), T).state is CriterionState.REPROVA
    assert evaluate_s2(ExtractionCoverage(100, 100, 100, 51), T).state is CriterionState.REPROVA


def test_s2_zero_files_is_indeterminate_and_broken_extractor_is_falha() -> None:
    assert evaluate_s2(ExtractionCoverage(0, 0, 0, 0), T).state is CriterionState.INDETERMINADO
    assert (
        evaluate_s2(ExtractionCoverage(None, None, None, None), T, failed=True).state
        is CriterionState.FALHA
    )


def test_a2_needs_k_min_pairs() -> None:
    assert evaluate_a2(4, T).state is CriterionState.PASSA
    assert evaluate_a2(3, T).state is CriterionState.REPROVA


def test_thresholds_reject_inconsistent_values() -> None:
    with pytest.raises(ContractViolation):
        FunnelV13Thresholds(min_human_prs_rq1=40)
    with pytest.raises(ContractViolation):
        FunnelV13Thresholds(min_parsed_ratio=1.5)


def test_a_ratio_just_below_the_threshold_is_not_rounded_up_to_pass() -> None:
    assert evaluate_a3(94_996, 100_000, T).state is CriterionState.REPROVA  # 94,996% < 95%
    assert evaluate_a3(95_000, 100_000, T).state is CriterionState.PASSA
    almost = ExtractionCoverage(100_000, 89_996, 100_000, 0)  # 89,996% < 90%
    assert evaluate_s2(almost, T).state is CriterionState.REPROVA
    unresolved = ExtractionCoverage(100_000, 100_000, 100_000, 50_004)  # 50,004% > 50%
    assert evaluate_s2(unresolved, T).state is CriterionState.REPROVA
