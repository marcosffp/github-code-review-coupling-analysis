import math

import pytest

from revarq.adapters.storage.codecs.decimal_codec import DecimalCodec
from revarq.domain.errors import ContractViolation


@pytest.mark.parametrize(
    ("places", "value", "expected"),
    [(4, 0.123456, "0.1235"), (2, 48.0, "48.00"), (4, 1.0, "1.0000"), (4, -0.25, "-0.2500")],
)
def test_encode_uses_fixed_places(places: int, value: float, expected: str) -> None:
    assert DecimalCodec(places).encode(value) == expected


def test_encode_drops_sign_of_negative_zero() -> None:
    assert DecimalCodec(4).encode(-0.00001) == "0.0000"


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_encode_rejects_non_finite(value: float) -> None:
    with pytest.raises(ContractViolation):
        DecimalCodec(4).encode(value)


def test_decode_parses_float() -> None:
    assert DecimalCodec(4).decode("0.1235") == pytest.approx(0.1235)


@pytest.mark.parametrize("raw", ["abc", "nan", "0,5", "1e5", " 1 ", "1_0", "٣", "inf"])
def test_decode_rejects_invalid(raw: str) -> None:
    with pytest.raises(ContractViolation):
        DecimalCodec(4).decode(raw)


def test_negative_places_are_rejected() -> None:
    with pytest.raises(ContractViolation):
        DecimalCodec(-1)


def test_decode_normalizes_negative_zero() -> None:
    value = DecimalCodec(4).decode("-0.0000")

    assert value == 0.0
    assert math.copysign(1, value) == 1
