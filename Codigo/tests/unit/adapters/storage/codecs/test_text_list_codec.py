import pytest

from revarq.adapters.storage.codecs.text_list_codec import TextListCodec
from revarq.domain.errors import ContractViolation


@pytest.mark.parametrize(("items", "raw"), [(("C7", "C9"), "C7;C9"), (("core",), "core"), ((), "")])
def test_round_trip(items: tuple[str, ...], raw: str) -> None:
    codec = TextListCodec()

    assert codec.encode(items) == raw
    assert codec.decode(raw) == items


def test_encode_rejects_item_with_separator() -> None:
    with pytest.raises(ContractViolation):
        TextListCodec().encode(("a;b",))


@pytest.mark.parametrize("items", [("",), ("a", "")])
def test_encode_rejects_empty_items(items: tuple[str, ...]) -> None:
    with pytest.raises(ContractViolation):
        TextListCodec().encode(items)


@pytest.mark.parametrize("raw", ["a;;b", ";a", "a;"])
def test_decode_rejects_empty_items(raw: str) -> None:
    with pytest.raises(ContractViolation):
        TextListCodec().decode(raw)
