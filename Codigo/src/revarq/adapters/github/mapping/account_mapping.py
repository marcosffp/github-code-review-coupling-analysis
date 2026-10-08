"""Mapeamento de autores do GraphQL para contas."""

from collections.abc import Mapping
from types import MappingProxyType

from revarq.adapters.github.mapping.json_reader import JsonReader
from revarq.domain.models.account import Account, AccountKind

__all__ = ["account_from_actor"]

_KINDS: Mapping[str, AccountKind] = MappingProxyType(
    {"User": AccountKind.USER, "Bot": AccountKind.BOT, "Organization": AccountKind.ORGANIZATION}
)


def account_from_actor(actor: JsonReader | None) -> Account | None:
    """``None`` representa um usuário apagado (ghost, tipo ``unknown`` no protocolo).

    Tipos que o estudo não distingue (``Mannequin``, contas de empresa) viram ``unknown``.
    """
    if actor is None:
        return None
    kind = _KINDS.get(actor.string("__typename"), AccountKind.UNKNOWN)
    return Account(login=actor.string("login"), kind=kind)
