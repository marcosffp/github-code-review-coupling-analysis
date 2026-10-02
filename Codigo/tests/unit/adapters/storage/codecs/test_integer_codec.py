import pytest

from revarq.adapters.storage.codecs.integer_codec import IntegerCodec
from revarq.domain.errors import ContractViolation


def test_round_trip() -> None:
    codec = IntegerCodec()

    assert codec.encode(42) == "42"
    assert codec.decode("42") == 42


def test_encode_rejects_booleans() -> None:
    with pytest.raises(ContractViolation):
        IntegerCodec().encode(True)


@pytest.mark.parametrize("raw", ["4.0", "abc", "", "NA", " 1 ", "1_0", "+5", "٣"])
def test_decode_rejects_non_integers(raw: str) -> None:
    with pytest.raises(ContractViolation):
        IntegerCodec().decode(raw)
