import math

import pytest

from revarq.adapters.analysis.statsmodels_regression import StatsmodelsRegression
from revarq.domain.errors import ContractViolation
from revarq.ports.statistical_tests import Regression, UnestimableRegression

_TOLERANCE = 1e-9


def _coefficients(regression: Regression) -> dict[str, float]:
    return {term.name: term.coefficient for term in regression.terms}


def test_exact_linear_relation_is_recovered() -> None:
    # y = 2 + 3x sem erro: intercepto 2, inclinação 3 e R2 = 1.
    result = StatsmodelsRegression().ols([5, 8, 11, 14, 17], {"x": [1, 2, 3, 4, 5]})

    assert [term.name for term in result.terms] == ["intercept", "x"]
    assert _coefficients(result)["intercept"] == pytest.approx(2.0, abs=_TOLERANCE)
    assert _coefficients(result)["x"] == pytest.approx(3.0, abs=_TOLERANCE)
    assert result.r_squared == pytest.approx(1.0, abs=_TOLERANCE)
    assert (result.n, result.dropped) == (5, ())


def test_classic_example_matches_hand_computation() -> None:
    # x=1..5, y=[2,4,5,4,5]: Sxy=6, Sxx=10 -> inclinação 0,6; intercepto 4-0,6*3 = 2,2.
    # resíduos -0,8; 0,6; 1; -0,6; -0,2 -> SQE=2,4; SQT=6; R2 = 1-2,4/6 = 0,6.
    # s2 = 2,4/3 = 0,8; ep(inclinação)=sqrt(0,8/10); ep(intercepto)=sqrt(0,8*(1/5+9/10)).
    # p (t de Student, 3 gl): t=2,1213 -> 0,12403; t=2,3452 -> 0,10074.
    result = StatsmodelsRegression().ols([2, 4, 5, 4, 5], {"x": [1, 2, 3, 4, 5]})
    intercept, slope = result.terms

    assert intercept.coefficient == pytest.approx(2.2, abs=_TOLERANCE)
    assert intercept.std_error == pytest.approx(math.sqrt(0.88), abs=_TOLERANCE)
    assert intercept.p_value == pytest.approx(0.1007435, abs=1e-6)
    assert slope.coefficient == pytest.approx(0.6, abs=_TOLERANCE)
    assert slope.std_error == pytest.approx(math.sqrt(0.08), abs=_TOLERANCE)
    assert slope.p_value == pytest.approx(0.1240271, abs=1e-6)
    assert result.r_squared == pytest.approx(0.6, abs=_TOLERANCE)


def test_text_column_becomes_dummies_with_alphabetical_reference() -> None:
    # y = 1 + 2x + 5*[g = b]; a categoria "a" é a referência.
    x = [1, 2, 3, 4, 5, 6]
    g = ["b", "a", "b", "a", "a", "b"]
    y = [1 + 2 * xi + (5 if gi == "b" else 0) for xi, gi in zip(x, g, strict=True)]

    result = StatsmodelsRegression().ols(y, {"x": x, "g": g})

    assert [term.name for term in result.terms] == ["intercept", "x", "g_b"]
    assert _coefficients(result) == pytest.approx({"intercept": 1.0, "x": 2.0, "g_b": 5.0})
    assert result.r_squared == pytest.approx(1.0, abs=_TOLERANCE)


def test_three_categories_drop_only_the_first_alphabetically() -> None:
    # y = 1 + 2x + 3*[g = b] + 7*[g = c]
    x = [1, 2, 3, 4, 5, 6, 7, 8, 9]
    g = ["c", "b", "a", "b", "c", "a", "a", "c", "b"]
    bonus = {"a": 0, "b": 3, "c": 7}
    y = [1 + 2 * xi + bonus[gi] for xi, gi in zip(x, g, strict=True)]

    result = StatsmodelsRegression().ols(y, {"x": x, "g": g})

    assert [term.name for term in result.terms] == ["intercept", "x", "g_b", "g_c"]
    assert _coefficients(result) == pytest.approx(
        {"intercept": 1.0, "x": 2.0, "g_b": 3.0, "g_c": 7.0}
    )


def test_constant_columns_are_dropped_and_reported() -> None:
    result = StatsmodelsRegression().ols(
        [5, 8, 11, 14, 17],
        {"x": [1, 2, 3, 4, 5], "k": [1, 1, 1, 1, 1], "tipo": ["a"] * 5},
    )

    assert [term.name for term in result.terms] == ["intercept", "x"]
    assert result.dropped == ("k", "tipo")


@pytest.mark.parametrize(
    ("y", "predictors"),
    [
        ([1.0, 2.0], {"x": [1.0, 2.0]}),
        ([1.0, 2.0], {"x": [1.0, 2.0], "z": [3.0, 1.0]}),
        ([], {"x": []}),
    ],
)
def test_too_few_observations_are_rejected(
    y: list[float], predictors: dict[str, list[float]]
) -> None:
    with pytest.raises(UnestimableRegression):
        StatsmodelsRegression().ols(y, predictors)


def test_collinear_predictors_are_rejected() -> None:
    with pytest.raises(UnestimableRegression, match="collinear"):
        StatsmodelsRegression().ols(
            [1, 3, 2, 5, 4], {"x": [1, 2, 3, 4, 5], "twice": [2, 4, 6, 8, 10]}
        )


def test_constant_response_is_rejected() -> None:
    with pytest.raises(UnestimableRegression, match="constant"):
        StatsmodelsRegression().ols([1, 1, 1, 1], {"x": [1, 2, 3, 4]})


@pytest.mark.parametrize(
    "predictors",
    [{}, {"k": [1, 1, 1, 1]}, {"k": [1, 1, 1, 1], "tipo": ["a"] * 4}],
    ids=["no-columns", "constant", "constant-and-text"],
)
def test_no_variable_predictor_is_reported_as_such(predictors: dict[str, list[float]]) -> None:
    with pytest.raises(UnestimableRegression, match="no variable predictors"):
        StatsmodelsRegression().ols([1, 2, 3, 5], predictors)


def test_too_few_observations_message_is_specific() -> None:
    with pytest.raises(UnestimableRegression, match="observations"):
        StatsmodelsRegression().ols([1.0, 2.0], {"x": [1.0, 2.0]})


@pytest.mark.parametrize("bad", [math.nan, math.inf])
def test_non_finite_values_are_rejected(bad: float) -> None:
    with pytest.raises(ContractViolation):
        StatsmodelsRegression().ols([1, 2, bad, 4, 6], {"x": [1, 2, 3, 4, 5]})
    with pytest.raises(ContractViolation):
        StatsmodelsRegression().ols([1, 2, 3, 4, 6], {"x": [1, 2, bad, 4, 5]})


def test_column_with_wrong_length_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        StatsmodelsRegression().ols([1, 2, 3, 4, 6], {"x": [1, 2, 3]})


def test_column_mixing_numbers_and_text_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        StatsmodelsRegression().ols([1, 2, 3, 4, 6], {"x": [1, 2, "a", 4, 5]})
