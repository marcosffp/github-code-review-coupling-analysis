import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.review_metrics import iteration_rate, review_density


@pytest.mark.parametrize(
    ("comments", "files", "expected"),
    [(5, 4, 1.25), (0, 3, 0.0)],
)
def test_review_density(comments: int, files: int, expected: float) -> None:
    assert review_density(comments, files) == pytest.approx(expected)


def test_review_density_rejects_zero_changed_files() -> None:
    with pytest.raises(ContractViolation):
        review_density(1, 0)


@pytest.mark.parametrize(
    ("iterations", "hours", "expected"),
    [(2, 96, 0.5), (3, 5, 3.0), (0, 48, 0.0)],
)
def test_iteration_rate(iterations: int, hours: float, expected: float) -> None:
    assert iteration_rate(iterations, hours) == pytest.approx(expected)
