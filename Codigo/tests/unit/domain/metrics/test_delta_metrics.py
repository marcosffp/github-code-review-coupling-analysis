import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.metrics.delta_metrics import delta_i, delta_relative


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
