from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.sha import Sha
from tests.fakes.contract_builders import snapshot_row


def test_a_snapshot_with_a_commit_exposes_it() -> None:
    row = snapshot_row(2, char="b")

    assert row.commit == CommitPoint(Sha("b" * 40), row.window_end - timedelta(days=1))


def test_an_empty_snapshot_has_no_commit_but_a_reason() -> None:
    row = snapshot_row(1, char=None)

    assert row.commit is None
    assert row.reason == "no commit yet"


def test_a_commit_exactly_at_the_window_end_is_valid() -> None:
    row = snapshot_row(1)

    assert replace(row, committed_at=row.window_end).commit is not None


@pytest.mark.parametrize("window", [0, -1])
def test_window_must_be_positive(window: int) -> None:
    with pytest.raises(ContractViolation, match="window"):
        snapshot_row(window)


def test_commit_after_the_window_end_is_rejected() -> None:
    row = snapshot_row(1)

    with pytest.raises(ContractViolation, match="after the end"):
        replace(row, committed_at=row.window_end + timedelta(seconds=1))


def test_a_sha_needs_its_commit_date() -> None:
    with pytest.raises(ContractViolation, match="needs committed_at"):
        snapshot_row(1, committed_at=None)


def test_a_sha_cannot_carry_a_reason() -> None:
    with pytest.raises(ContractViolation, match="only applies to an empty sha"):
        snapshot_row(1, reason="why")


@pytest.mark.parametrize("reason", [None, " "])
def test_an_empty_sha_needs_a_non_blank_reason(reason: str | None) -> None:
    with pytest.raises(ContractViolation):
        snapshot_row(1, char=None, reason=reason)


def test_an_empty_sha_cannot_carry_a_commit_date() -> None:
    with pytest.raises(ContractViolation, match="requires a sha"):
        snapshot_row(1, char=None, committed_at=datetime(2024, 1, 1, tzinfo=UTC))


def test_dates_must_be_aware() -> None:
    with pytest.raises(ContractViolation, match="timezone-aware"):
        snapshot_row(1, window_end=datetime(2024, 1, 1))  # noqa: DTZ001
