import math

import pytest

from revarq.adapters.analysis.scipy_statistics import ScipyStatistics
from revarq.domain.errors import ContractViolation

_TOLERANCE = 1e-9


def test_descriptives_of_one_outlier_match_hand_computation() -> None:
    # valores [1, 2, 3, 4, 100]: soma 110, média 22.
    # desvios -21,-20,-19,-18,78 -> quadrados somam 7610; variância amostral 7610/4 = 1902,5.
    # quartis por interpolação linear em (n-1)p: posições 1, 2 e 3 -> q1=2, mediana=3, q3=4.
    # assimetria amostral: m2=7610/5, m3=444600/5, g1=m3/m2^1,5, G1=g1*sqrt(n(n-1))/(n-2).
    result = ScipyStatistics().descriptives([1, 2, 3, 4, 100])

    assert result.n == 5
    assert result.mean == pytest.approx(22.0, abs=_TOLERANCE)
    assert result.std == pytest.approx(math.sqrt(1902.5), abs=_TOLERANCE)
    assert result.minimum == 1.0
    assert result.q1 == pytest.approx(2.0, abs=_TOLERANCE)
    assert result.median == pytest.approx(3.0, abs=_TOLERANCE)
    assert result.q3 == pytest.approx(4.0, abs=_TOLERANCE)
    assert result.maximum == 100.0
    expected_g1 = (444600 / 5) / (7610 / 5) ** 1.5
    assert result.skewness == pytest.approx(expected_g1 * math.sqrt(20) / 3, abs=1e-9)


def test_quartiles_interpolate_linearly() -> None:
    # [1, 2, 3, 4]: posição (n-1)p = 0,75 -> 1,75; 1,5 -> 2,5; 2,25 -> 3,25.
    result = ScipyStatistics().descriptives([4, 1, 3, 2])

    assert result.q1 == pytest.approx(1.75, abs=_TOLERANCE)
    assert result.median == pytest.approx(2.5, abs=_TOLERANCE)
    assert result.q3 == pytest.approx(3.25, abs=_TOLERANCE)


def test_descriptives_of_empty_input_are_all_empty() -> None:
    result = ScipyStatistics().descriptives([])

    assert result.n == 0
    assert (result.mean, result.std, result.minimum, result.q1) == (None, None, None, None)
    assert (result.median, result.q3, result.maximum, result.skewness) == (None,) * 4


def test_descriptives_of_one_value_have_no_spread() -> None:
    result = ScipyStatistics().descriptives([7.0])

    assert result.n == 1
    assert result.mean == 7.0
    assert result.median == 7.0
    assert result.std is None
    assert result.skewness is None


def test_descriptives_of_two_values_have_std_but_no_skewness() -> None:
    result = ScipyStatistics().descriptives([1.0, 3.0])

    assert result.std == pytest.approx(math.sqrt(2.0), abs=_TOLERANCE)
    assert result.skewness is None


def test_descriptives_of_constant_values_have_no_skewness() -> None:
    result = ScipyStatistics().descriptives([2.0, 2.0, 2.0, 2.0])

    assert result.std == 0.0
    assert result.skewness is None


def test_spearman_matches_textbook_example() -> None:
    # postos de x: 1..5; postos de y=[5,6,7,8,7]: 1, 2, 3,5, 5, 3,5 (empate).
    # soma dos produtos dos desvios = 8; soma dos quadrados = 10 e 9,5; rho = 8/sqrt(95).
    # p bicaudal: t = rho*sqrt(3/(1-rho^2)) = 2,4887 com 3 graus de liberdade -> p = 0,08859.
    result = ScipyStatistics().spearman([1, 2, 3, 4, 5], [5, 6, 7, 8, 7])

    assert result.rho == pytest.approx(8 / math.sqrt(95), abs=_TOLERANCE)
    assert result.p_value == pytest.approx(0.0885870, abs=1e-6)
    assert result.n == 5


def test_spearman_perfect_monotonic_relation_has_rho_one() -> None:
    result = ScipyStatistics().spearman([1, 2, 3, 4], [10, 20, 30, 400])

    assert result.rho == pytest.approx(1.0, abs=_TOLERANCE)


def test_spearman_inverse_relation_has_rho_minus_one() -> None:
    result = ScipyStatistics().spearman([1, 2, 3, 4], [4, 3, 2, 1])

    assert result.rho == pytest.approx(-1.0, abs=_TOLERANCE)


@pytest.mark.parametrize(
    ("x", "y"),
    [([1, 1, 1, 1], [1, 2, 3, 4]), ([1, 2, 3, 4], [5, 5, 5, 5])],
)
def test_spearman_with_a_constant_series_has_no_rho(x: list[float], y: list[float]) -> None:
    result = ScipyStatistics().spearman(x, y)

    assert (result.rho, result.p_value, result.n) == (None, None, 4)


def test_spearman_with_fewer_than_three_pairs_has_no_rho() -> None:
    result = ScipyStatistics().spearman([1, 2], [2, 1])

    assert (result.rho, result.p_value, result.n) == (None, None, 2)


def test_spearman_of_empty_input_has_zero_pairs() -> None:
    assert ScipyStatistics().spearman([], []).n == 0


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_non_finite_values_are_rejected(bad: float) -> None:
    stats = ScipyStatistics()

    with pytest.raises(ContractViolation):
        stats.descriptives([1.0, bad])
    with pytest.raises(ContractViolation):
        stats.spearman([1.0, 2.0, 3.0], [1.0, bad, 3.0])
    with pytest.raises(ContractViolation):
        stats.spearman([bad, 2.0, 3.0], [1.0, 2.0, 3.0])


def test_spearman_with_different_lengths_is_rejected() -> None:
    with pytest.raises(ContractViolation):
        ScipyStatistics().spearman([1.0, 2.0, 3.0], [1.0, 2.0])


def test_increasing_series_of_six_points_is_a_significant_increase() -> None:
    # tau = 1 (15 pares concordantes). p exato = 2/6! = 2/720 = 0,0027778.
    result = ScipyStatistics().trend([1, 2, 3, 4, 5, 6])

    assert result.tau == pytest.approx(1.0, abs=_TOLERANCE)
    assert result.p_value == pytest.approx(2 / 720, abs=1e-9)
    assert (result.direction, result.n) == ("increasing", 6)


def test_decreasing_series_is_a_significant_decrease() -> None:
    result = ScipyStatistics().trend([6, 5, 4, 3, 2, 1])

    assert result.tau == pytest.approx(-1.0, abs=_TOLERANCE)
    assert result.p_value == pytest.approx(2 / 720, abs=1e-9)
    assert result.direction == "decreasing"


def test_constant_series_has_no_trend() -> None:
    result = ScipyStatistics().trend([2.0] * 6)

    assert (result.tau, result.p_value, result.direction, result.n) == (None, None, "none", 6)


def test_missing_values_are_skipped_keeping_their_position() -> None:
    # 5 pontos válidos, todos concordantes: tau = 1 e p exato = 2/5! = 0,0166667.
    result = ScipyStatistics().trend([1, 2, None, 4, 5, 6])

    assert result.tau == pytest.approx(1.0, abs=_TOLERANCE)
    assert result.p_value == pytest.approx(2 / 120, abs=1e-9)
    assert (result.direction, result.n) == ("increasing", 5)


def test_three_valid_points_are_too_few() -> None:
    result = ScipyStatistics().trend([1, None, 2, 3, None])

    assert (result.tau, result.p_value, result.direction, result.n) == (None, None, "none", 3)


def test_trend_of_empty_series_has_no_points() -> None:
    assert ScipyStatistics().trend([]).n == 0


def test_series_that_is_not_significant_has_no_direction_but_keeps_tau_and_p() -> None:
    # [3,1,2,5,4,6]: 12 pares concordantes e 3 discordantes, tau = (12-3)/15 = 0,6;
    # p exato bicaudal = 98/720 = 0,13611 (>= 0,05).
    result = ScipyStatistics().trend([3, 1, 2, 5, 4, 6])

    assert result.tau == pytest.approx(0.6, abs=_TOLERANCE)
    assert result.p_value == pytest.approx(98 / 720, abs=1e-9)
    assert result.direction == "none"


def test_ties_use_the_mann_kendall_normal_approximation() -> None:
    # [1,2,3,3,5,6]: 14 pares concordantes, 0 discordantes e 1 par empatado -> S = 14.
    # Var(S) = [n(n-1)(2n+5) - t(t-1)(2t+5)]/18 = (6*5*17 - 2*1*9)/18 = 492/18 = 27,3333.
    # Z = (S - 1)/sqrt(Var) = 13/5,22813 = 2,48655 e p = 2*(1 - Phi(Z)) = erfc(Z/sqrt 2) = 0,012899.
    # tau-b = S/sqrt((15 - 0)*(15 - 1)) = 14/sqrt(210).
    result = ScipyStatistics().trend([1, 2, 3, 3, 5, 6])

    assert result.p_value == pytest.approx(0.0128989, abs=1e-6)
    assert result.tau == pytest.approx(14 / math.sqrt(210), abs=_TOLERANCE)
    assert result.direction == "increasing"


def test_ties_with_a_weak_trend_are_not_significant() -> None:
    # [1,3,2,4,3,5]: C=12, D=2 e um par empatado -> S = 10; mesma variância 27,3333;
    # Z = 9/5,22813 = 1,72146 e p = erfc(Z/sqrt 2) = 0,085168 (> 0,05).
    result = ScipyStatistics().trend([1, 3, 2, 4, 3, 5])

    assert result.tau == pytest.approx(10 / math.sqrt(210), abs=_TOLERANCE)
    assert result.p_value == pytest.approx(0.0851679, abs=1e-6)
    assert result.direction == "none"


def test_balanced_series_with_ties_has_a_p_value_of_one() -> None:
    # [2,3,3,2,3,2]: sinais por posição = +3, -2, -2, +1, -1 -> S = -1; Z = (S + 1)/sqrt(Var) = 0.
    result = ScipyStatistics().trend([2, 3, 3, 2, 3, 2])

    assert result.p_value == pytest.approx(1.0, abs=_TOLERANCE)
    assert result.direction == "none"


@pytest.mark.parametrize("bad", [math.nan, math.inf])
def test_trend_rejects_non_finite_values(bad: float) -> None:
    with pytest.raises(ContractViolation):
        ScipyStatistics().trend([1.0, bad, 3.0, 4.0])
