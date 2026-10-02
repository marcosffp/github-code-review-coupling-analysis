import pytest

from revarq.adapters.github.mapping.account_mapping import account_from_actor
from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.domain.errors import PermanentError
from revarq.domain.models.account import Account


def test_user_actor() -> None:
    actor = JsonReader({"__typename": "User", "login": "alice"})

    assert account_from_actor(actor) == Account("alice", is_bot_type=False)


def test_bot_actor() -> None:
    actor = JsonReader({"__typename": "Bot", "login": "dependabot"})

    assert account_from_actor(actor) == Account("dependabot", is_bot_type=True)


def test_ghost_actor_is_none() -> None:
    assert account_from_actor(None) is None


def test_missing_login_is_permanent_error() -> None:
    with pytest.raises(PermanentError, match=r"login"):
        account_from_actor(JsonReader({"__typename": "User"}))


def test_missing_typename_is_permanent_error() -> None:
    with pytest.raises(PermanentError, match=r"__typename"):
        account_from_actor(JsonReader({"login": "alice"}))
