from datetime import UTC, datetime, timedelta, timezone

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.window_index import WindowIndex
from revarq.domain.rules.window_assigner import WindowAssigner

_R0 = datetime(2024, 1, 1, tzinfo=UTC)
_R1 = datetime(2024, 2, 1, tzinfo=UTC)
_R2 = datetime(2024, 3, 1, tzinfo=UTC)


def _release(position: int, date: datetime, repo: str = "o/r") -> ReleaseRecord:
    return ReleaseRecord(
        repo_id=RepoId.from_full_name(repo),
        release_index=ReleaseIndex(position),
        tag=f"v{position}",
        commit_sha=Sha("a" * 40),
        release_date=date,
    )


def _assigner() -> WindowAssigner:
    return WindowAssigner([_release(0, _R0), _release(1, _R1), _release(2, _R2)])


def test_windows_are_w1_to_wn() -> None:
    assert _assigner().windows == (WindowIndex(1), WindowIndex(2))


def test_bounds_are_previous_and_closing_release_dates() -> None:
    assert _assigner().bounds(WindowIndex(1)) == (_R0, _R1)
    assert _assigner().bounds(WindowIndex(2)) == (_R1, _R2)


def test_bounds_of_unknown_window_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        _assigner().bounds(WindowIndex(3))


def test_moment_exactly_at_release_belongs_to_closing_window() -> None:
    assert _assigner().window_of(_R1) == WindowIndex(1)
    assert _assigner().window_of(_R2) == WindowIndex(2)


def test_moment_after_release_belongs_to_next_window() -> None:
    assert _assigner().window_of(_R1 + timedelta(seconds=1)) == WindowIndex(2)


def test_moment_inside_first_window() -> None:
    assert _assigner().window_of(_R0 + timedelta(seconds=1)) == WindowIndex(1)


def test_moment_at_or_before_r0_is_outside() -> None:
    assert _assigner().window_of(_R0) is None
    assert _assigner().window_of(_R0 - timedelta(days=1)) is None


def test_moment_after_last_release_is_outside() -> None:
    assert _assigner().window_of(_R2 + timedelta(seconds=1)) is None


def test_non_utc_moment_is_compared_in_utc() -> None:
    brt = timezone(timedelta(hours=-3))
    just_after_r1 = datetime(2024, 1, 31, 21, 0, 1, tzinfo=brt)  # 2024-02-01T00:00:01Z

    assert _assigner().window_of(just_after_r1) == WindowIndex(2)
    assert _assigner().window_of(datetime(2024, 1, 31, 21, 0, tzinfo=brt)) == WindowIndex(1)


def test_non_utc_release_dates_are_normalized_to_utc() -> None:
    brt = timezone(timedelta(hours=-3))
    assigner = WindowAssigner([_release(0, _R0.astimezone(brt)), _release(1, _R1.astimezone(brt))])

    assert assigner.bounds(WindowIndex(1)) == (_R0, _R1)
    assert assigner.bounds(WindowIndex(1))[0].utcoffset() == timedelta(0)


def test_naive_moment_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        _assigner().window_of(datetime(2024, 1, 15))  # noqa: DTZ001


def test_requires_at_least_two_releases() -> None:
    with pytest.raises(ContractViolation):
        WindowAssigner([_release(0, _R0)])
    with pytest.raises(ContractViolation):
        WindowAssigner([])


def test_out_of_order_releases_are_rejected() -> None:
    with pytest.raises(ContractViolation):
        WindowAssigner([_release(1, _R1), _release(0, _R0)])


def test_non_contiguous_indexes_are_rejected() -> None:
    with pytest.raises(ContractViolation):
        WindowAssigner([_release(0, _R0), _release(2, _R2)])


def test_indexes_not_starting_at_r0_are_rejected() -> None:
    with pytest.raises(ContractViolation):
        WindowAssigner([_release(1, _R1), _release(2, _R2)])


def test_mixed_repos_are_rejected() -> None:
    with pytest.raises(ContractViolation):
        WindowAssigner([_release(0, _R0), _release(1, _R1, repo="o/other")])


def test_non_increasing_dates_are_rejected() -> None:
    with pytest.raises(ContractViolation):
        WindowAssigner([_release(0, _R0), _release(1, _R0)])
    with pytest.raises(ContractViolation):
        WindowAssigner([_release(0, _R1), _release(1, _R0)])
