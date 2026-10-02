import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.calculation_status import CalculationStatus
from revarq.domain.models.delta_record import DeltaRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha


def _delta(
    values: dict[str, float | None] | None = None,
    *,
    pr_id: int = 7,
    status: CalculationStatus = CalculationStatus.FAILURE,
) -> DeltaRecord:
    return DeltaRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=pr_id,
        sha_pre=Sha("a" * 40),
        sha_pos=Sha("b" * 40),
        status=status,
        **(values or {}),
    )


def test_failed_calculation_keeps_values_missing() -> None:
    record = _delta()

    assert (record.asi_pre, record.asi_pos, record.delta_i, record.delta_relative) == (
        None,
        None,
        None,
        None,
    )


def test_rejects_negative_pr_id() -> None:
    with pytest.raises(ContractViolation, match="pr_id"):
        _delta(pr_id=-1)


@pytest.mark.parametrize("field", ["asi_pre", "asi_pos", "delta_i"])
@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_rejects_non_finite_values(field: str, value: float) -> None:
    with pytest.raises(ContractViolation, match=field):
        _delta({field: value})


@pytest.mark.parametrize("value", [-0.1, math.nan, math.inf])
def test_rejects_invalid_delta_relative(value: float) -> None:
    with pytest.raises(ContractViolation, match="delta_relative"):
        _delta({"delta_relative": value})


def test_ok_status_with_all_values_is_accepted() -> None:
    values: dict[str, float | None] = {
        "asi_pre": 0.4,
        "asi_pos": 0.5,
        "delta_i": 0.1,
        "delta_relative": 0.25,
    }
    record = _delta(values, status=CalculationStatus.OK)

    assert record.delta_i == 0.1


@pytest.mark.parametrize("missing", ["asi_pre", "asi_pos", "delta_i", "delta_relative"])
def test_ok_status_requires_every_value(missing: str) -> None:
    values: dict[str, float | None] = {
        "asi_pre": 0.4,
        "asi_pos": 0.5,
        "delta_i": 0.1,
        "delta_relative": 0.25,
    }
    values[missing] = None

    with pytest.raises(ContractViolation, match=missing):
        _delta(values, status=CalculationStatus.OK)
