import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.release_index import ReleaseIndex
from revarq.domain.models.release_metrics_record import ReleaseMetricsRecord
from revarq.domain.models.repo_id import RepoId


def _metrics(
    asi: float | None = 0.42,
    delta_i_release: float | None = None,
    mean_sar_period: float | None = None,
) -> ReleaseMetricsRecord:
    return ReleaseMetricsRecord(
        repo_id=RepoId("psf", "requests"),
        release_index=ReleaseIndex(0),
        asi=asi,
        delta_i_release=delta_i_release,
        mean_sar_period=mean_sar_period,
    )


def test_first_release_has_no_period_values() -> None:
    record = _metrics()

    assert record.asi == 0.42
    assert record.delta_i_release is None


@pytest.mark.parametrize("field", ["asi", "mean_sar_period"])
@pytest.mark.parametrize("value", [-0.1, 1.1, math.nan])
def test_rejects_unit_interval_violations(field: str, value: float) -> None:
    with pytest.raises(ContractViolation, match=field):
        _metrics(**{field: value})


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_rejects_non_finite_delta_i_release(value: float) -> None:
    with pytest.raises(ContractViolation, match="delta_i_release"):
        _metrics(delta_i_release=value)


def test_accepts_signed_delta_and_missing_values() -> None:
    record = _metrics(asi=None, delta_i_release=-0.3, mean_sar_period=1.0)

    assert (record.asi, record.delta_i_release, record.mean_sar_period) == (None, -0.3, 1.0)
