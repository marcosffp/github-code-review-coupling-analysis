import dataclasses
from typing import Any

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_record import RepositoryRecord
from revarq.domain.models.repository_status import RepositoryStatus


def _record(status: RepositoryStatus) -> RepositoryRecord:
    return RepositoryRecord(
        repo_id=RepoId("psf", "requests"),
        member=Member.P5,
        language=Language.PYTHON,
        status=status,
    )


def test_optional_metrics_default_to_missing() -> None:
    record = _record(RepositoryStatus.REJECTED)

    assert record.stable_release_count is None
    assert record.failed_criteria == ()


@pytest.mark.parametrize(
    ("status", "accepted"),
    [
        (RepositoryStatus.STARTER, True),
        (RepositoryStatus.RESERVE, True),
        (RepositoryStatus.REJECTED, False),
        (RepositoryStatus.EXTRACTOR_FAILURE, False),
    ],
)
def test_is_accepted_only_for_starters_and_reserves(
    status: RepositoryStatus, accepted: bool
) -> None:
    assert _record(status).is_accepted is accepted


def test_record_is_immutable() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        _record(RepositoryStatus.STARTER).status = RepositoryStatus.REJECTED  # type: ignore[misc]


@pytest.mark.parametrize("field_name", ["stable_release_count", "merged_pr_total", "module_count"])
def test_rejects_negative_counts(field_name: str) -> None:
    extra: dict[str, Any] = {field_name: -1}
    with pytest.raises(ContractViolation, match=field_name):
        RepositoryRecord(
            repo_id=RepoId("psf", "requests"),
            member=Member.P5,
            language=Language.PYTHON,
            status=RepositoryStatus.STARTER,
            **extra,
        )


@pytest.mark.parametrize("field_name", ["reviewed_pr_ratio", "bot_pr_ratio"])
def test_rejects_ratio_above_one(field_name: str) -> None:
    extra: dict[str, Any] = {field_name: 1.5}
    with pytest.raises(ContractViolation, match=field_name):
        RepositoryRecord(
            repo_id=RepoId("psf", "requests"),
            member=Member.P5,
            language=Language.PYTHON,
            status=RepositoryStatus.STARTER,
            **extra,
        )


@pytest.mark.parametrize("position", [0, -1])
def test_draw_position_must_be_at_least_one(position: int) -> None:
    with pytest.raises(ContractViolation, match="draw_position"):
        dataclasses.replace(_record(RepositoryStatus.RESERVE), draw_position=position)


def test_draw_position_defaults_to_missing() -> None:
    assert _record(RepositoryStatus.RESERVE).draw_position is None
