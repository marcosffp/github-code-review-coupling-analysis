import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.pull_request_metrics_record import PullRequestMetricsRecord
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.models.repo_id import RepoId


def _metrics(**overrides: float) -> PullRequestMetricsRecord:
    values: dict[str, float] = {
        "pr_id": 7,
        "review_density": 1.25,
        "iteration_rate": 0.5,
        "relative_coverage": 0.5,
        "review_activity_score": 0.41,
        "changed_lines": 80,
        "modules_ratio": 0.2,
    }
    values.update(overrides)
    return PullRequestMetricsRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=int(values["pr_id"]),
        review_density=values["review_density"],
        iteration_rate=values["iteration_rate"],
        relative_coverage=values["relative_coverage"],
        review_activity_score=values["review_activity_score"],
        changed_lines=int(values["changed_lines"]),
        modules_ratio=values["modules_ratio"],
        pr_type=PullRequestType.FEAT,
    )


def _record_with(
    delta_i: float | None = None, delta_relative: float | None = None
) -> PullRequestMetricsRecord:
    return PullRequestMetricsRecord(
        repo_id=RepoId("psf", "requests"),
        pr_id=7,
        review_density=1.25,
        iteration_rate=0.5,
        relative_coverage=0.5,
        review_activity_score=0.41,
        changed_lines=80,
        modules_ratio=0.2,
        pr_type=PullRequestType.FEAT,
        delta_i=delta_i,
        delta_relative=delta_relative,
    )


def test_delta_values_are_missing_outside_delta_sample() -> None:
    record = _metrics()

    assert record.delta_i is None
    assert record.delta_relative is None


@pytest.mark.parametrize(
    "field",
    [
        "pr_id",
        "review_density",
        "iteration_rate",
        "relative_coverage",
        "changed_lines",
        "modules_ratio",
    ],
)
def test_rejects_negative_values(field: str) -> None:
    with pytest.raises(ContractViolation, match=field):
        _metrics(**{field: -1})


@pytest.mark.parametrize("value", [-0.1, 1.1, math.nan])
def test_rejects_review_activity_score_outside_unit_interval(value: float) -> None:
    with pytest.raises(ContractViolation, match="review_activity_score"):
        _metrics(review_activity_score=value)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_rejects_non_finite_delta_i(value: float) -> None:
    with pytest.raises(ContractViolation, match="delta_i"):
        _record_with(delta_i=value)


@pytest.mark.parametrize("value", [-0.1, math.nan, math.inf])
def test_rejects_invalid_delta_relative(value: float) -> None:
    with pytest.raises(ContractViolation, match="delta_relative"):
        _record_with(delta_relative=value)


def test_accepts_signed_delta_i_and_non_negative_delta_relative() -> None:
    record = _record_with(delta_i=-0.2, delta_relative=0.5)

    assert (record.delta_i, record.delta_relative) == (-0.2, 0.5)
