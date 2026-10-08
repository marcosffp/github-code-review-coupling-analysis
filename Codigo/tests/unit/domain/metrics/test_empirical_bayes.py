import pytest

from revarq.domain.metrics.empirical_bayes import shrink

_TOLERANCE = 1e-12


def test_estimates_match_the_hand_calculation() -> None:
    # A=[0,2], B=[4], C=[4,6,8]: N=6, m=3, mu=4, ybar=(1,4,6)
    # sigma2 = (2+8)/3 = 10/3; QMB = (2*9+0+3*4)/2 = 15; n0 = (6-14/6)/2 = 11/6
    # tau2 = (15-10/3)/(11/6) = 70/11; B = n*tau2/(n*tau2+sigma2) = (42/53, 21/32, 63/74)
    result = shrink([[0.0, 2.0], [4.0], [4.0, 6.0, 8.0]])

    assert result.grand_mean == pytest.approx(4.0, abs=_TOLERANCE)
    assert result.within_variance == pytest.approx(10 / 3, abs=_TOLERANCE)
    assert result.between_variance == pytest.approx(70 / 11, abs=_TOLERANCE)
    assert result.estimates == pytest.approx((86 / 53, 4.0, 211 / 37), abs=1e-9)


def test_a_unit_with_one_observation_is_pulled_toward_the_mean() -> None:
    result = shrink([[0.0, 2.0], [10.0], [4.0, 6.0, 8.0]])

    single = result.estimates[1]
    assert single is not None
    assert 4.0 < single < 10.0  # entre a média global e a observação


def test_without_between_unit_variance_everyone_gets_the_grand_mean() -> None:
    result = shrink([[1.0, 3.0], [1.0, 3.0], [2.0, 2.0, 2.0]])

    assert result.between_variance == 0.0
    assert result.estimates == pytest.approx((2.0, 2.0, 2.0))


def test_without_noise_nobody_is_shrunk() -> None:
    result = shrink([[1.0, 1.0], [5.0, 5.0], [9.0]])

    assert result.within_variance == 0.0
    assert result.estimates == pytest.approx((1.0, 5.0, 9.0))


def test_an_empty_unit_has_no_estimate_and_does_not_count() -> None:
    with_empty = shrink([[0.0, 2.0], [], [4.0], [4.0, 6.0, 8.0]])
    without = shrink([[0.0, 2.0], [4.0], [4.0, 6.0, 8.0]])

    assert with_empty.estimates[1] is None
    assert [with_empty.estimates[i] for i in (0, 2, 3)] == list(without.estimates)


def test_one_unit_only_keeps_its_own_mean() -> None:
    result = shrink([[], [2.0, 4.0]])

    assert result.estimates == (None, 3.0)
    assert result.between_variance is None


def test_all_single_observation_units_are_not_estimable() -> None:
    result = shrink([[1.0], [2.0]])

    assert result.estimates == (None, None)
    assert result.within_variance is None
    assert result.grand_mean == 1.5


def test_nothing_at_all() -> None:
    assert shrink([]).estimates == ()
    assert shrink([[], []]).estimates == (None, None)
