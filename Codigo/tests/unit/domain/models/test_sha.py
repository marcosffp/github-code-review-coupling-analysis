import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.sha import Sha

_VALID = "a" * 40


def test_accepts_forty_hex_characters_and_lowercases() -> None:
    sha = Sha("ABCDEF0123" * 4)

    assert sha.value == "abcdef0123" * 4
    assert str(sha) == sha.value


@pytest.mark.parametrize("raw", ["a" * 39, "a" * 41, "g" * 40, ""])
def test_rejects_invalid_sha(raw: str) -> None:
    with pytest.raises(ContractViolation):
        Sha(raw)


def test_equal_values_are_equal() -> None:
    assert Sha(_VALID) == Sha(_VALID.upper())
