import pytest

from revarq.adapters.storage.codecs.json_text_list_codec import JsonTextListCodec
from revarq.adapters.storage.codecs.sha_list_codec import ShaListCodec
from revarq.domain.errors import ContractViolation
from revarq.domain.models.sha import Sha

_A = Sha("a" * 40)
_B = Sha("b" * 40)


@pytest.mark.parametrize(
    ("items", "raw"),
    [
        (("bug", "good first issue"), '["bug", "good first issue"]'),
        (("a;b", 'say "hi"', "linha\nnova", "ação \U0001f600"), None),
        ((), "[]"),
    ],
)
def test_json_list_round_trips_any_text(items: tuple[str, ...], raw: str | None) -> None:
    codec = JsonTextListCodec()

    encoded = codec.encode(items)

    if raw is not None:
        assert encoded == raw
    assert codec.decode(encoded) == items


@pytest.mark.parametrize("raw", ["", "bug", '{"a": 1}', "[1, 2]", "[null]"])
def test_json_list_rejects_anything_that_is_not_a_list_of_text(raw: str) -> None:
    with pytest.raises(ContractViolation):
        JsonTextListCodec().decode(raw)


@pytest.mark.parametrize(
    ("items", "raw"),
    [((_A, _B), f"{_A};{_B}"), ((_A,), str(_A)), ((), "")],
)
def test_sha_list_round_trip(items: tuple[Sha, ...], raw: str) -> None:
    codec = ShaListCodec()

    assert codec.encode(items) == raw
    assert codec.decode(raw) == items


@pytest.mark.parametrize("raw", ["abc", f"{_A};", f"{_A};;{_B}"])
def test_sha_list_rejects_malformed_values(raw: str) -> None:
    with pytest.raises(ContractViolation):
        ShaListCodec().decode(raw)
