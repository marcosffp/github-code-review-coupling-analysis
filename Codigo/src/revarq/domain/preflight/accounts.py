"""Identidade das contas dos tokens e conflitos entre integrantes (decisão 8)."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from revarq.domain.models.invariants import require_non_blank
from revarq.domain.models.member import Member

__all__ = ["TokenIdentity", "account_conflicts", "shared_accounts"]


@dataclass(frozen=True, slots=True)
class TokenIdentity:
    """Um token já resolvido: ``token_id`` é um prefixo do hash (nunca o token) e o ``account_id``
    vem da API (``viewer.databaseId``)."""

    token_id: str
    account_id: str
    login: str

    def __post_init__(self) -> None:
        require_non_blank(self.token_id, "token_id")
        require_non_blank(self.account_id, "account_id")


def shared_accounts(identities: Sequence[TokenIdentity]) -> dict[str, tuple[str, ...]]:
    """Contas com mais de um token: elas dividem uma só cota, então mais tokens não ajudam."""
    by_account: dict[str, list[str]] = defaultdict(list)
    for identity in identities:
        by_account[identity.account_id].append(identity.token_id)
    return {account: tuple(tokens) for account, tokens in by_account.items() if len(tokens) > 1}


def account_conflicts(
    identities: Sequence[TokenIdentity], registry: Mapping[str, Member], member: Member
) -> list[str]:
    """Contas deste integrante que o registro atribui a outro integrante."""
    return [
        f"account {identity.account_id} ({identity.login}) belongs to "
        f"{registry[identity.account_id]}"
        for identity in identities
        if identity.account_id in registry and registry[identity.account_id] != member
    ]
