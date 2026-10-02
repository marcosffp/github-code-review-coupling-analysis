"""Mapeamento de autores do GraphQL para contas."""

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.domain.models.account import Account

__all__ = ["account_from_actor"]

_BOT_TYPENAME = "Bot"


def account_from_actor(actor: JsonReader | None) -> Account | None:
    """``None`` representa um usuário apagado (ghost)."""
    if actor is None:
        return None
    return Account(
        login=actor.string("login"),
        is_bot_type=actor.string("__typename") == _BOT_TYPENAME,
    )
