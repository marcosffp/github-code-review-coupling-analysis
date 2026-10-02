import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.delta_metrics import delta_i, delta_relative, release_deltas


def test_delta_i_is_post_minus_pre() -> None:
    assert delta_i(0.5, 0.625) == pytest.approx(0.125)


def test_delta_i_can_be_negative() -> None:
    assert delta_i(0.6, 0.4) == pytest.approx(-0.2)


def test_delta_relative_uses_absolute_value() -> None:
    assert delta_relative(-0.4, 2) == pytest.approx(0.2)
    assert delta_relative(0.4, 4) == pytest.approx(0.1)


def test_delta_relative_rejects_zero_touched_modules() -> None:
    with pytest.raises(ContractViolation):
        delta_relative(0.1, 0)


def test_release_deltas_skip_first_and_propagate_missing() -> None:
    result = release_deltas([0.4, 0.5, None, 0.6])

    assert result == [None, pytest.approx(0.1), None, None]


@pytest.mark.parametrize("bad", [math.nan, math.inf])
def test_non_finite_inputs_are_rejected(bad: float) -> None:
    with pytest.raises(ContractViolation):
        delta_i(bad, 0.5)
    with pytest.raises(ContractViolation):
        delta_i(0.5, bad)
    with pytest.raises(ContractViolation):
        delta_relative(bad, 1)
    with pytest.raises(ContractViolation):
        release_deltas([0.1, bad])


def test_release_deltas_single_element() -> None:
    assert release_deltas([0.4]) == [None]


def test_release_deltas_of_empty_list_is_empty() -> None:
    assert release_deltas([]) == []
