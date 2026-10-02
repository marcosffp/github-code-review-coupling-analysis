from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta, timezone

import pytest

from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.criteria.c04_active import ActiveRepositoryCriterion
from revarq.domain.errors import ContractViolation
from tests.fakes.fake_evidence import FakeEvidence

_NOW = datetime(2026, 1, 1, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class _NoPullRequestCountEvidence(FakeEvidence):
    def merged_prs_last_24_months(self) -> int:
        raise AssertionError("merged_prs_last_24_months must not be called")


def _evidence(
    last_commit_age: timedelta = timedelta(days=1),
    merged_prs_24m: int = 200,
    now: datetime = _NOW,
) -> FakeEvidence:
    base = FakeEvidence()
    metadata = replace(base.metadata(), last_commit_at=now - last_commit_age)
    return replace(
        base, repository_metadata=metadata, current_time=now, merged_prs_24m=merged_prs_24m
    )


def _criterion(thresholds: AcceptanceThresholds | None = None) -> ActiveRepositoryCriterion:
    return ActiveRepositoryCriterion(thresholds or AcceptanceThresholds())


def test_code() -> None:
    assert _criterion().code == "C4"


def test_passes_for_a_recent_commit_and_enough_merged_prs() -> None:
    result = _criterion().evaluate(_evidence())

    assert result.passed is True
    assert result.code == "C4"


def test_passes_exactly_at_the_window_boundary() -> None:
    result = _criterion().evaluate(_evidence(last_commit_age=timedelta(days=180)))

    assert result.passed is True
    assert result.detail.startswith("days_since_last_commit=180 <= 180")


def test_age_is_floored_to_whole_days_so_the_detail_never_contradicts_the_verdict() -> None:
    almost_next_day = timedelta(days=180, hours=23, minutes=59, seconds=59)

    result = _criterion().evaluate(_evidence(last_commit_age=almost_next_day))

    assert result.passed is True
    assert "days_since_last_commit=180 <= 180" in result.detail


def test_fails_once_a_whole_day_beyond_the_window_has_elapsed() -> None:
    result = _criterion().evaluate(_evidence(last_commit_age=timedelta(days=181)))

    assert result.passed is False
    assert result.detail == "days_since_last_commit=181 > 180"


def test_window_follows_active_months_at_thirty_days_each() -> None:
    criterion = _criterion(AcceptanceThresholds(active_months=1))

    assert criterion.evaluate(_evidence(last_commit_age=timedelta(days=30))).passed is True
    assert criterion.evaluate(_evidence(last_commit_age=timedelta(days=31))).passed is False


def test_passes_exactly_at_the_merged_pr_threshold() -> None:
    assert _criterion().evaluate(_evidence(merged_prs_24m=100)).passed is True


def test_fails_below_the_merged_pr_threshold() -> None:
    result = _criterion().evaluate(_evidence(merged_prs_24m=99))

    assert result.passed is False
    assert result.detail == "merged_prs_last_24_months=99 < 100"


def test_is_lazy_when_the_commit_check_fails() -> None:
    base = _evidence(last_commit_age=timedelta(days=400))
    evidence = _NoPullRequestCountEvidence(
        repository_metadata=base.repository_metadata, current_time=base.current_time
    )

    result = _criterion().evaluate(evidence)

    assert result.passed is False
    assert result.detail == "days_since_last_commit=400 > 180"


def test_compares_instants_across_time_zones() -> None:
    now = datetime(2026, 1, 1, 12, tzinfo=timezone(timedelta(hours=-5)))
    base = _evidence(now=now)
    metadata = replace(base.metadata(), last_commit_at=datetime(2025, 7, 5, 17, tzinfo=UTC))

    result = _criterion().evaluate(replace(base, repository_metadata=metadata))

    assert result.passed is True
    assert "days_since_last_commit=180 <= 180" in result.detail


def test_last_commit_after_now_is_clock_skew_and_passes_with_age_zero() -> None:
    result = _criterion().evaluate(_evidence(last_commit_age=timedelta(seconds=-30)))

    assert result.passed is True
    assert "days_since_last_commit=0 <= 180" in result.detail
    assert "clock skew" in result.detail


def test_no_skew_note_for_a_regular_commit() -> None:
    assert "skew" not in _criterion().evaluate(_evidence()).detail


def test_rejects_naive_now() -> None:
    naive = datetime(2026, 1, 1)  # noqa: DTZ001
    evidence = replace(_evidence(), current_time=naive)

    with pytest.raises(ContractViolation):
        _criterion().evaluate(evidence)


def test_rejects_negative_merged_pr_count() -> None:
    with pytest.raises(ContractViolation):
        _criterion().evaluate(_evidence(merged_prs_24m=-1))
