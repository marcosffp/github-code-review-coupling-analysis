import pytest

from revarq.adapters.storage.codecs.flag_codec import FlagCodec
from revarq.domain.errors import ContractViolation


@pytest.mark.parametrize(("value", "raw"), [(True, "1"), (False, "0")])
def test_round_trip(value: bool, raw: str) -> None:
    codec = FlagCodec()

    assert codec.encode(value) == raw
    assert codec.decode(raw) is value


@pytest.mark.parametrize("raw", ["true", "2", "", "sim"])
def test_decode_rejects_other_values(raw: str) -> None:
    with pytest.raises(ContractViolation):
        FlagCodec().decode(raw)
