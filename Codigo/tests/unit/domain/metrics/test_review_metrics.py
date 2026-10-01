import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.review_metrics import review_density


@pytest.mark.parametrize(
    ("comments", "files", "expected"),
    [(5, 4, 1.25), (0, 3, 0.0)],
)
def test_review_density(comments: int, files: int, expected: float) -> None:
    assert review_density(comments, files) == pytest.approx(expected)


def test_review_density_rejects_zero_changed_files() -> None:
    with pytest.raises(ContractViolation):
        review_density(1, 0)
