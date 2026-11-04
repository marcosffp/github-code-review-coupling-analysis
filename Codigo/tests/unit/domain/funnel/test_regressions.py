"""Defeitos achados na revisão completa do funil; cada teste prende um deles."""

from datetime import UTC, datetime, timedelta, timezone

from revarq.application.funnel_v13.evidence import (
    COLLECT_AFTER,
    COLLECT_UNTIL,
    COUNT_FIRST,
    COUNT_LAST,
    STUDY_END,
    STUDY_START,
)
from revarq.domain.funnel.criteria import ExtractionCoverage, evaluate_s2, evaluate_t5
from revarq.domain.funnel.states import CriterionState
from revarq.domain.funnel.thresholds import FunnelV13Thresholds

T = FunnelV13Thresholds()


def test_t5_compares_the_utc_date_whatever_the_offset_of_the_timestamp() -> None:
    minus_three = timezone(timedelta(hours=-3))
    # 2023-06-30 22:00 em UTC-3 é 2023-07-01 01:00 em UTC: já está no período
    inside = datetime(2023, 6, 30, 22, tzinfo=minus_three)
    # 2023-07-01 00:30 em UTC+2 é 2023-06-30 22:30 em UTC: ainda fora
    plus_two = timezone(timedelta(hours=2))
    outside = datetime(2023, 7, 1, 0, 30, tzinfo=plus_two)

    assert evaluate_t5(inside, T).state is CriterionState.PASSA
    assert evaluate_t5(outside, T).state is CriterionState.REPROVA


def test_s2_with_unresolved_imports_and_no_measured_edge_does_not_pass() -> None:
    no_edges_but_unresolved = ExtractionCoverage(100, 100, 0, 7)
    no_edges_nothing_unresolved = ExtractionCoverage(100, 100, 0, 0)

    assert evaluate_s2(no_edges_but_unresolved, T).state is CriterionState.REPROVA
    assert evaluate_s2(no_edges_nothing_unresolved, T).state is CriterionState.PASSA


def test_s2_boundaries_are_inclusive_for_both_ratios() -> None:
    assert evaluate_s2(ExtractionCoverage(100, 90, 100, 50), T).state is CriterionState.PASSA
    assert evaluate_s2(ExtractionCoverage(100, 90, 100, 51), T).state is CriterionState.REPROVA
    assert evaluate_s2(ExtractionCoverage(100, 89, 100, 0), T).state is CriterionState.REPROVA


def test_the_query_windows_cover_exactly_the_study_period() -> None:
    one_second = timedelta(seconds=1)

    assert COUNT_FIRST == STUDY_START
    assert STUDY_END - one_second == COUNT_LAST  # a contagem do GitHub é inclusiva
    assert COLLECT_UNTIL == COUNT_LAST
    # a coleta filtra (início, fim]: começa 1 s antes para incluir o instante exato do início
    assert STUDY_START - one_second == COLLECT_AFTER
    assert datetime(2026, 10, 24, tzinfo=UTC) == STUDY_END
