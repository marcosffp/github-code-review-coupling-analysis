"""Identifica contas de bot (1.4 passo 2, D3)."""

from collections.abc import Iterable

from revarq.domain.models.account import Account
from revarq.domain.models.invariants import require_non_blank

__all__ = ["BotDetector"]

_BOT_SUFFIX = "[bot]"


class BotDetector:
    def __init__(self, extra_logins: Iterable[str] = ()) -> None:
        logins = tuple(login.strip() for login in extra_logins)
        for login in logins:
            require_non_blank(login, "extra login")
        self._extra_logins = frozenset(login.lower() for login in logins)

    def is_bot(self, account: Account | None) -> bool:
        if account is None:
            return False
        login = account.login.lower()
        return account.is_bot_type or login.endswith(_BOT_SUFFIX) or login in self._extra_logins

    def is_human(self, account: Account | None) -> bool:
        return account is not None and not self.is_bot(account)
