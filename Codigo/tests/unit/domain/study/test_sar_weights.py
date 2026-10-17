import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.study.sar_weights import (
    DEFAULT_SAR_WEIGHTS,
    EQUAL_SAR_WEIGHTS,
    SAR_FACTORS,
    SarWeights,
)


def _weights(**changes: object) -> SarWeights:
    values: dict[str, object] = {
        "comments": 0.4,
        "iterations": 0.1,
        "coverage": 0.3,
        "reviewers": 0.2,
        "justifications": dict.fromkeys(SAR_FACTORS, "motivo"),
    }
    values.update(changes)
    return SarWeights(**values)  # type: ignore[arg-type]


def test_the_default_weights_sum_to_one_and_every_factor_is_justified() -> None:
    assert sum(DEFAULT_SAR_WEIGHTS.as_tuple()) == pytest.approx(1.0)
    assert all(DEFAULT_SAR_WEIGHTS.justifications[factor].strip() for factor in SAR_FACTORS)


def test_the_equal_weights_are_the_simple_mean_of_the_sensitivity() -> None:
    assert EQUAL_SAR_WEIGHTS.as_tuple() == (0.25, 0.25, 0.25, 0.25)


def test_the_weights_are_hashable_and_comparable() -> None:
    assert hash(_weights()) == hash(_weights())
    assert _weights() == _weights()
    assert _weights() != _weights(comments=0.3, iterations=0.2)


def test_weights_that_do_not_sum_to_one_are_refused() -> None:
    with pytest.raises(ContractViolation, match="sum to 1"):
        _weights(comments=0.5)


def test_a_missing_or_blank_justification_is_refused() -> None:
    blank = {**dict.fromkeys(SAR_FACTORS, "motivo"), "coverage": "  "}
    with pytest.raises(ContractViolation, match="coverage needs a justification"):
        _weights(justifications=blank)
    with pytest.raises(ContractViolation, match="comments needs a justification"):
        _weights(justifications={"iterations": "x", "coverage": "x", "reviewers": "x"})


def test_a_justification_for_an_unknown_factor_is_refused() -> None:
    extra = {**dict.fromkeys(SAR_FACTORS, "motivo"), "stars": "motivo"}
    with pytest.raises(ContractViolation, match="unknown SAR factor"):
        _weights(justifications=extra)


@pytest.mark.parametrize("bad", [-0.1, 1.5, float("nan")])
def test_a_weight_outside_zero_one_is_refused(bad: float) -> None:
    with pytest.raises(ContractViolation, match="within"):
        _weights(comments=bad)


def test_a_zero_weight_is_allowed_but_still_needs_its_justification() -> None:
    weights = _weights(comments=0.0, iterations=0.4, coverage=0.4, reviewers=0.2)

    assert weights.comments == 0.0
