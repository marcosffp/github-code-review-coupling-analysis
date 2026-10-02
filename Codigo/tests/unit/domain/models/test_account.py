import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import Account


def test_creates_with_login() -> None:
    assert Account("alice").login == "alice"


@pytest.mark.parametrize("login", ["", " "])
def test_rejects_blank_login(login: str) -> None:
    with pytest.raises(ContractViolation):
        Account(login)


def test_is_bot_type_defaults_to_false() -> None:
    assert Account("alice").is_bot_type is False
