"""Pool de tokens com o orçamento de rate limit de cada token e recurso."""

import threading
from collections.abc import Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from datetime import datetime
from typing import Final, NamedTuple

from revarq.domain.errors import ConfigurationError, ContractViolation

__all__ = ["TokenPool"]

_FLOOR_DIVISOR: Final = 10


class _Budget(NamedTuple):
    remaining: int
    reset_at: datetime
    limit: int | None


def _validate_tokens(tokens: Sequence[str]) -> None:
    if not tokens:
        raise ConfigurationError("the token pool must have at least one token")
    if any(not token.strip() for token in tokens):
        raise ConfigurationError("the token pool contains a blank token")
    if len(set(tokens)) != len(tokens):
        raise ConfigurationError("the token pool contains duplicated tokens")


def _effective_floor(floor: int, limit: int | None) -> int:
    """O piso nunca passa de um décimo do limite do balde (a busca tem só 30 por minuto)."""
    return floor if limit is None else min(floor, limit // _FLOOR_DIVISOR)


class TokenPool:
    """Tokens e orçamentos de rate limit, seguros para várias threads.

    Uma única trava protege ``_budgets``; as seções críticas só leem e gravam
    memória, nunca dormem nem fazem E/S (quem espera o reset é o chamador, fora
    da trava).
    """

    def __init__(self, tokens: Sequence[str], accounts: Mapping[str, str] | None = None) -> None:
        _validate_tokens(tokens)
        self._tokens: tuple[str, ...] = tuple(tokens)
        self._accounts = None if accounts is None else dict(accounts)
        self._budgets: dict[tuple[str, str], _Budget] = {}
        self._lock = threading.Lock()
        self._gates: dict[str, threading.Lock] = {}

    def __len__(self) -> int:
        return len(self._tokens)

    def __repr__(self) -> str:
        return f"TokenPool(size={len(self._tokens)})"

    def _key(self, token: str) -> str:
        """A cota é da conta (decisão 8): tokens da mesma conta dividem um orçamento."""
        return token if self._accounts is None else self._accounts.get(token, token)

    def gate(self, token: str) -> AbstractContextManager[object]:
        """Uma requisição em voo por conta. Sem mapa de contas, não serializa nada."""
        if self._accounts is None:
            return nullcontext()
        with self._lock:
            return self._gates.setdefault(self._key(token), threading.Lock())

    def usable(self, floor: int, now: datetime, resource: str) -> str | None:
        if floor < 0:
            raise ContractViolation(f"floor must be >= 0, got {floor}")
        with self._lock:
            for token in self._tokens:
                if self._is_usable(token, resource, floor, now):
                    return token
        return None

    def record(
        self,
        token: str,
        resource: str,
        remaining: int,
        reset_at: datetime,
        limit: int | None = None,
    ) -> None:
        if token not in self._tokens:
            raise ContractViolation("cannot record a budget for a token outside the pool")
        with self._lock:
            self._budgets[(self._key(token), resource)] = _Budget(remaining, reset_at, limit)

    def earliest_reset(self, resource: str) -> datetime | None:
        with self._lock:
            resets = [b.reset_at for (_, name), b in self._budgets.items() if name == resource]
        return min(resets) if resets else None

    def _is_usable(self, token: str, resource: str, floor: int, now: datetime) -> bool:
        budget = self._budgets.get((self._key(token), resource))
        if budget is None:
            return True
        return budget.remaining > _effective_floor(floor, budget.limit) or budget.reset_at <= now
