from collections.abc import Callable, Mapping, Sequence

import pytest

from revarq.domain.errors import ContractViolation
from revarq.ports.statistical_tests import (
    Correlation,
    Descriptives,
    Regression,
    StatisticalTests,
    Trend,
    UnestimableRegression,
)


class _ConstantTests:
    def descriptives(self, values: Sequence[float]) -> Descriptives:
        return Descriptives(len(values), None, None, None, None, None, None, None, None)

    def spearman(self, x: Sequence[float], y: Sequence[float]) -> Correlation:
        return Correlation(None, None, len(x))

    def trend(self, values: Sequence[float | None]) -> Trend:
        return Trend(None, None, "none", len(values))

    def ols(
        self, y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]
    ) -> Regression:
        return Regression((), None, len(y), ())


def test_structural_implementation_satisfies_port() -> None:
    tests: StatisticalTests = _ConstantTests()

    assert tests.spearman([1.0], [2.0]).n == 1
    assert tests.trend([1.0, None]).direction == "none"
    assert tests.ols([1.0], {}).dropped == ()
    assert tests.descriptives([]).n == 0


@pytest.mark.parametrize(
    "build",
    [
        lambda: Descriptives(-1, None, None, None, None, None, None, None, None),
        lambda: Correlation(None, None, -1),
        lambda: Trend(None, None, "none", -1),
        lambda: Regression((), None, -1, ()),
    ],
)
def test_negative_sample_size_is_rejected(build: Callable[[], object]) -> None:
    with pytest.raises(ContractViolation):
        build()


def test_unestimable_regression_is_a_contract_violation() -> None:
    assert issubclass(UnestimableRegression, ContractViolation)
    with pytest.raises(ContractViolation):
        raise UnestimableRegression("constant response")
