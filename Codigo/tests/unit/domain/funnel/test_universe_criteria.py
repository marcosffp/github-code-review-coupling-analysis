from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.funnel.criteria import evaluate_t1, evaluate_t2, evaluate_t5, evaluate_t7
from revarq.domain.funnel.thresholds import FunnelV13Thresholds

T = FunnelV13Thresholds()


def test_t1_rejects_fork_mirror_and_unavailable_only() -> None:
    assert evaluate_t1(is_fork=False, is_mirror=False).state == "PASSA"
    assert evaluate_t1(is_fork=True, is_mirror=False).state == "REPROVA"
    assert evaluate_t1(is_fork=False, is_mirror=True).state == "REPROVA"
    assert evaluate_t1(is_fork=False, is_mirror=False, unavailable=True).detail.endswith(
        "unavailable"
    )


def test_t2_accepts_only_the_two_languages() -> None:
    assert evaluate_t2("Python").state == "PASSA"
    assert evaluate_t2("typescript").state == "PASSA"
    assert evaluate_t2("Rust").state == "REPROVA"
    assert evaluate_t2(None).state == "REPROVA"


def test_t5_boundary_is_inclusive() -> None:
    assert evaluate_t5(datetime(2023, 7, 1, 0, 0, tzinfo=UTC), T).state == "PASSA"
    assert evaluate_t5(datetime(2023, 6, 30, 23, 59, tzinfo=UTC), T).state == "REPROVA"


def test_t7_has_no_creation_floor_so_old_repositories_pass() -> None:
    assert evaluate_t7(datetime(2015, 3, 1, tzinfo=UTC), T).state == "PASSA"
    assert evaluate_t7(datetime(2021, 12, 31, 23, 59, tzinfo=UTC), T).state == "PASSA"
    assert evaluate_t7(datetime(2022, 1, 1, tzinfo=UTC), T).state == "PASSA"


def test_t7_exactly_two_years_at_the_study_cutoff_passes_and_one_day_less_fails() -> None:
    # referência = 2026-10-24 (corte as-of do calendário); limite = 2024-10-24, inclusive
    assert evaluate_t7(datetime(2024, 10, 24, 23, 59, 59, tzinfo=UTC), T).state == "PASSA"
    young = evaluate_t7(datetime(2024, 10, 25, 0, 0, tzinfo=UTC), T)
    assert young.state == "REPROVA"
    assert young.detail == "created_at=2024-10-25 > 2024-10-24"
    assert young.threshold == "<= 2024-10-24"


def test_t7_compares_the_utc_date_whatever_the_timezone_received() -> None:
    west = timezone(timedelta(hours=-3))
    # 2024-10-24 22:00 em -03:00 é 2024-10-25 01:00 UTC: já passou do limite
    assert evaluate_t7(datetime(2024, 10, 24, 22, 0, tzinfo=west), T).state == "REPROVA"
    assert evaluate_t7(datetime(2024, 10, 24, 20, 0, tzinfo=west), T).state == "PASSA"


def test_t7_uses_the_reference_date_given_not_the_execution_date() -> None:
    created = datetime(2024, 3, 1, tzinfo=UTC)
    assert evaluate_t7(created, T, reference=date(2026, 3, 1)).state == "PASSA"
    assert evaluate_t7(created, T, reference=date(2026, 2, 28)).state == "REPROVA"


def test_t7_leap_day_reference_falls_back_to_28_february() -> None:
    reference = date(2028, 2, 29)  # menos 2 anos: 2026-02-28 (2026 não é bissexto)
    assert evaluate_t7(datetime(2026, 2, 28, tzinfo=UTC), T, reference=reference).state == "PASSA"
    assert evaluate_t7(datetime(2026, 3, 1, tzinfo=UTC), T, reference=reference).state == "REPROVA"


def test_t7_missing_creation_date_is_indeterminate_never_a_rejection() -> None:
    outcome = evaluate_t7(None, T)
    assert outcome.state == "INDETERMINADO"
    assert outcome.value is None


def test_t7_minimum_age_is_a_threshold_and_must_be_positive() -> None:
    three = FunnelV13Thresholds(min_age_years=3)
    assert evaluate_t7(datetime(2023, 10, 24, tzinfo=UTC), three).state == "PASSA"
    assert evaluate_t7(datetime(2023, 10, 25, tzinfo=UTC), three).state == "REPROVA"
    with pytest.raises(ContractViolation):
        FunnelV13Thresholds(min_age_years=0)
