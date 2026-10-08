import pytest

from revarq.domain.errors import ContractViolation
from revarq.domain.models.account import Account, AccountKind


def test_kind_defaults_to_user() -> None:
    assert Account("alice").kind is AccountKind.USER


def test_bot_type_implies_bot_kind() -> None:
    assert Account("dependabot", is_bot_type=True).kind is AccountKind.BOT


def test_bot_kind_implies_bot_type() -> None:
    assert Account("dependabot", kind=AccountKind.BOT).is_bot_type is True


@pytest.mark.parametrize("kind", [AccountKind.ORGANIZATION, AccountKind.UNKNOWN])
def test_bot_type_conflicting_with_kind_is_rejected(kind: AccountKind) -> None:
    with pytest.raises(ContractViolation, match="kind"):
        Account("x", is_bot_type=True, kind=kind)


@pytest.mark.parametrize("kind", [AccountKind.USER, AccountKind.ORGANIZATION, AccountKind.UNKNOWN])
def test_non_bot_kinds_are_not_bot_type(kind: AccountKind) -> None:
    assert Account("x", kind=kind).is_bot_type is False


def test_equality_ignores_how_the_bot_kind_was_given() -> None:
    assert Account("b", is_bot_type=True) == Account("b", kind=AccountKind.BOT)


def test_kind_values() -> None:
    assert [kind.value for kind in AccountKind] == ["user", "bot", "organization", "unknown"]
