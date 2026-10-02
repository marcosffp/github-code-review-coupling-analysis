import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.instability import instability


@pytest.mark.parametrize(
    ("afferent", "efferent", "expected"),
    [(1, 3, 0.75), (2, 0, 0.0), (0, 2, 1.0)],
)
def test_instability_formula(afferent: int, efferent: int, expected: float) -> None:
    assert instability(afferent, efferent) == pytest.approx(expected)


def test_isolated_module_has_no_instability() -> None:
    assert instability(0, 0) is None


@pytest.mark.parametrize(("afferent", "efferent"), [(-1, 2), (2, -1)])
def test_negative_counts_are_rejected(afferent: int, efferent: int) -> None:
    with pytest.raises(ContractViolation):
        instability(afferent, efferent)
