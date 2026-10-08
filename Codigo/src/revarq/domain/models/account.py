"""Autor de PR, review ou comentário, como vem do GitHub."""

from dataclasses import dataclass
from enum import StrEnum

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_blank

__all__ = ["Account", "AccountKind"]


class AccountKind(StrEnum):
    """Tipo da conta (protocolo 7.2): ``unknown`` cobre tipos que o estudo não distingue."""

    USER = "user"
    BOT = "bot"
    ORGANIZATION = "organization"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Account:
    """Conta do GitHub.

    ``kind`` e ``is_bot_type`` descrevem o mesmo fato: ``is_bot_type`` verdadeiro dá
    ``kind=BOT`` (se ``kind`` ficou no padrão) e ``kind=BOT`` dá ``is_bot_type`` verdadeiro.
    Uma combinação contraditória é recusada. Conta apagada (ghost) continua sendo ``None``
    nos modelos, o que equivale a ``login="ghost"`` do tipo ``unknown``.
    """

    login: str
    is_bot_type: bool = False
    kind: AccountKind = AccountKind.USER

    def __post_init__(self) -> None:
        require_non_blank(self.login, "login")
        if self.is_bot_type and self.kind is AccountKind.USER:
            object.__setattr__(self, "kind", AccountKind.BOT)
        elif self.is_bot_type != (self.kind is AccountKind.BOT):
            if self.kind is AccountKind.BOT:
                object.__setattr__(self, "is_bot_type", True)
            else:
                raise ContractViolation(
                    f"account {self.login!r}: kind {self.kind.value} contradicts is_bot_type"
                )
