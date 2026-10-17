import math

import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.inference.confirmatory import (
    Verdict,
    benjamini_hochberg,
    holm_adjust,
    log_odds_sesoi,
    verdict_of,
)

_BETA = (-0.10, 0.10)


def test_holm_with_two_tests_follows_the_textbook() -> None:
    # p = 0,01 e 0,04: o menor vale 2 * 0,01; o seguinte, max(0,02, 1 * 0,04)
    assert holm_adjust([0.04, 0.01]) == pytest.approx([0.04, 0.02])


def test_holm_is_monotone_and_capped_at_one() -> None:
    # o menor p (0,20) vira 0,40; o maior (0,30) nunca fica abaixo do anterior
    assert holm_adjust([0.30, 0.20]) == pytest.approx([0.40, 0.40])
    assert holm_adjust([0.9, 0.8]) == pytest.approx([1.0, 1.0])
    assert holm_adjust([0.5]) == [0.5]
    assert holm_adjust([]) == []


def test_benjamini_hochberg_follows_the_textbook_and_is_monotone() -> None:
    # p = 0,01 / 0,02 / 0,03 / 0,5 com 4 testes: q = 0,04, 0,04, 0,04, 0,5
    q = benjamini_hochberg([0.5, 0.01, 0.03, 0.02])
    assert q == pytest.approx([0.5, 0.04, 0.04, 0.04])
    assert benjamini_hochberg([]) == []
    with pytest.raises(ContractViolation):
        benjamini_hochberg([-0.1])


def test_holm_refuses_an_invalid_p() -> None:
    with pytest.raises(ContractViolation):
        holm_adjust([1.2])


def test_the_odds_sesoi_is_the_log_of_0_83_and_1_20() -> None:
    low, high = log_odds_sesoi()

    assert math.exp(low) == pytest.approx(0.83)
    assert math.exp(high) == pytest.approx(1.20)


@pytest.mark.parametrize(
    ("estimate", "low", "high", "p", "expected"),
    [
        (-0.20, -0.30, -0.10, 0.01, Verdict.SUPPORTED),
        (0.20, 0.10, 0.30, 0.01, Verdict.CONTRARY),
        (-0.20, -0.30, -0.10, 0.20, Verdict.INCONCLUSIVE),  # grande, mas não significativo
        (
            -0.05,
            -0.08,
            -0.02,
            0.01,
            Verdict.INFORMATIVE_NULL,
        ),  # significativo, abaixo do SESOI
        (0.01, -0.05, 0.07, 0.80, Verdict.INFORMATIVE_NULL),
        (0.01, -0.30, 0.30, 0.80, Verdict.INCONCLUSIVE),  # IC largo
    ],
)
def test_the_verdict_labels(
    estimate: float, low: float, high: float, p: float, expected: Verdict
) -> None:
    assert verdict_of(estimate, low, high, p, _BETA) is expected


def test_an_underpowered_test_is_always_inconclusive() -> None:
    assert verdict_of(-0.2, -0.3, -0.1, 0.001, _BETA, underpowered=True) is Verdict.INCONCLUSIVE


def test_the_sesoi_must_straddle_zero() -> None:
    with pytest.raises(ContractViolation):
        verdict_of(0.0, -1, 1, 0.5, (0.1, 0.2))
