"""Pool de tokens com o orçamento de rate limit de cada token e recurso."""

import hashlib
import threading
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Final, NamedTuple

from revarq.domain.errors import ConfigurationError, ContractViolation

__all__ = ["PoolLanes", "TokenPool", "TokenSnapshot", "TokenStatus", "token_id"]

MAX_FORBIDDEN_STRIKES: Final = 3

_FLOOR_DIVISOR: Final = 10


def token_id(token: str) -> str:
    """Identificador estável e não reversível do token, para logs e relatórios."""
    return hashlib.sha256(token.encode()).hexdigest()[:8]


class TokenStatus(StrEnum):
    ACTIVE = "active"
    COOLING = "cooling"
    DISABLED = "disabled"


@dataclass(slots=True)
class _State:
    status: TokenStatus = TokenStatus.ACTIVE
    until: datetime | None = None
    reason: str | None = None
    requests: int = 0
    waited_seconds: float = 0.0
    units_done: int = 0
    forbidden_strikes: int = 0
    secondary_streak: int = 0
    errors: Counter[str] = field(default_factory=Counter)


@dataclass(frozen=True, slots=True)
class TokenSnapshot:
    """O que se sabe de um token, sem o token: para o relatório e o log."""

    token_id: str
    account: str
    status: TokenStatus
    until: datetime | None
    reason: str | None
    requests: int
    waited_seconds: float
    units_done: int
    errors: Mapping[str, int]
    remaining: Mapping[str, int | None]
    resets: Mapping[str, datetime]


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

    **Uma pista por token (decisão 11).** Cada thread ganha uma pista de origem na primeira vez
    que pede um token (a ordem de chegada, em rodízio) e a usa enquanto ela tiver orçamento. As
    pistas começam pelo primeiro token de cada conta, então threads diferentes trabalham em
    contas diferentes ao mesmo tempo, em vez de todas disputarem o primeiro token. Só quando a
    pista de origem está sem orçamento a thread empresta o próximo token utilizável.
    """

    def __init__(
        self,
        tokens: Sequence[str],
        accounts: Mapping[str, str] | None = None,
        *,
        disabled_ids: Sequence[str] = (),
        notify: Callable[[str], None] | None = None,
    ) -> None:
        _validate_tokens(tokens)
        self._tokens: tuple[str, ...] = tuple(tokens)
        self._accounts = None if accounts is None else dict(accounts)
        self._notify = notify
        self._states: dict[str, _State] = {token: _State() for token in self._tokens}
        for token in self._tokens:
            if token_id(token) in set(disabled_ids):
                self._states[token].status = TokenStatus.DISABLED
                self._states[token].reason = "disabled by configuration"
        self._budgets: dict[tuple[str, str], _Budget] = {}
        self._lock = threading.Lock()
        self._gates: dict[str, threading.Lock] = {}
        self._lanes = self._lane_order()
        self._bound = threading.local()
        self._home = threading.local()
        self._threads_seen = 0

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
        """O token da pista desta thread, ou o próximo com orçamento; ``None`` se nenhum tem."""
        if floor < 0:
            raise ContractViolation(f"floor must be >= 0, got {floor}")
        with self._lock:
            start = self._home_lane()
            for offset in range(len(self._lanes)):
                token = self._lanes[(start + offset) % len(self._lanes)]
                if self._is_usable(token, resource, floor, now):
                    return token
        return None

    def _home_lane(self) -> int:
        """A pista de origem da thread que chama (chamado com a trava tomada)."""
        lane: int | None = getattr(self._home, "lane", None)
        if lane is None:
            lane = self._threads_seen % len(self._lanes)
            self._threads_seen += 1
            self._home.lane = lane
        return lane

    def _lane_order(self) -> tuple[str, ...]:
        """Um token por conta primeiro, depois os demais: as pistas independentes vêm antes."""
        firsts: list[str] = []
        rest: list[str] = []
        accounts: set[str] = set()
        for token in self._tokens:
            account = self._key(token)
            (rest if account in accounts else firsts).append(token)
            accounts.add(account)
        return (*firsts, *rest)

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
        state = self._states[token]
        if state.status is TokenStatus.DISABLED:
            return False
        if state.until is not None and state.until > now:
            return False
        budget = self._budgets.get((self._key(token), resource))
        if budget is None:
            return True
        return budget.remaining > _effective_floor(floor, budget.limit) or budget.reset_at <= now

    # ---- estado por token e pistas dedicadas (uma thread por conta) ----------------------

    def lanes(self) -> tuple[str, ...]:
        """As pistas: uma por conta (os tokens da mesma conta dividem a cota), na ordem dos tokens.

        O identificador da pista é o da conta (ou o ``token_id`` do primeiro token, se a conta é
        desconhecida). Pistas só com tokens desabilitados não entram.
        """
        with self._lock:
            return tuple(
                lane for lane in self._lane_tokens() if self._lane_live_token(lane) is not None
            )

    def bind(self, lane: str) -> None:
        """Dedica a thread que chama a esta pista: ela só usará os tokens dela."""
        if lane not in self._lane_tokens():
            raise ContractViolation("unknown lane")
        self._bound.lane = lane

    def is_bound(self) -> bool:
        return getattr(self._bound, "lane", None) is not None

    def bound_token(self) -> str | None:
        """O token vigente da pista desta thread (o primeiro não desabilitado), ou ``None``."""
        lane: str | None = getattr(self._bound, "lane", None)
        if lane is None:
            raise ContractViolation("this thread is not bound to a lane")
        with self._lock:
            return self._lane_live_token(lane)

    def any_live(self) -> bool:
        """Algum token ainda não foi desabilitado?"""
        with self._lock:
            return any(s.status is not TokenStatus.DISABLED for s in self._states.values())

    def lane_token(self, lane: str) -> str | None:
        with self._lock:
            return self._lane_live_token(lane)

    def lane_label(self, lane: str) -> str:
        """Texto seguro para log: ``lane tk-<id do token vigente>``."""
        token = self.lane_token(lane)
        return f"lane tk-{token_id(token)}" if token is not None else f"lane {lane[:8]} (no token)"

    def ready_at(self, token: str, resource: str, floor: int, now: datetime) -> datetime | None:
        """``None`` se o token pode fazer o pedido agora; senão, quando poderá."""
        with self._lock:
            state = self._states[token]
            if state.status is TokenStatus.DISABLED:
                return None
            if state.until is not None and state.until > now:
                return state.until
            budget = self._budgets.get((self._key(token), resource))
            if budget is None:
                return None
            if budget.remaining > _effective_floor(floor, budget.limit) or budget.reset_at <= now:
                return None
            return budget.reset_at

    def lane_ready_at(self, lane: str, now: datetime) -> datetime | None:
        """Quando a pista volta a atender (esfriamento do token); ``None`` se já atende."""
        with self._lock:
            token = self._lane_live_token(lane)
            state = None if token is None else self._states[token]
            if state is not None and state.until is not None and state.until > now:
                return state.until
            return None

    def count_request(self, token: str) -> None:
        with self._lock:
            self._states[token].requests += 1

    def count_unit(self, token: str) -> None:
        with self._lock:
            self._states[token].units_done += 1

    def count_wait(self, token: str, seconds: float) -> None:
        with self._lock:
            self._states[token].waited_seconds += seconds

    def count_error(self, token: str, kind: str) -> None:
        with self._lock:
            self._states[token].errors[kind] += 1

    def cool(self, token: str, until: datetime, reason: str) -> None:
        """O token fica de fora até ``until`` (cota esgotada ou limite secundário)."""
        with self._lock:
            state = self._states[token]
            if state.status is TokenStatus.DISABLED:
                return
            state.status, state.until, state.reason = TokenStatus.COOLING, until, reason
            state.errors[reason] += 1
        self._say(f"token tk-{token_id(token)} cooling until {until:%H:%M:%SZ}: {reason}")

    def disable(self, token: str, reason: str) -> None:
        """Credencial recusada ou permissão ausente de forma repetida: não volta nesta execução."""
        with self._lock:
            state = self._states[token]
            if state.status is TokenStatus.DISABLED:
                return
            state.status, state.until, state.reason = TokenStatus.DISABLED, None, reason
            state.errors[reason] += 1
        self._say(f"token tk-{token_id(token)} disabled: {reason}")

    def secondary_streak(self, token: str, *, hit: bool) -> int:
        """Quantos limites secundários seguidos o token levou (zera num sucesso)."""
        with self._lock:
            state = self._states[token]
            state.secondary_streak = state.secondary_streak + 1 if hit else 0
            return state.secondary_streak

    def forbidden(self, token: str, *, hit: bool) -> int:
        """403 sem rate limit seguidos (permissão); ``hit=False`` zera. Não troca de conta."""
        with self._lock:
            state = self._states[token]
            state.forbidden_strikes = state.forbidden_strikes + 1 if hit else 0
            if hit:
                state.errors["forbidden"] += 1
            return state.forbidden_strikes

    def snapshots(self, now: datetime) -> tuple[TokenSnapshot, ...]:
        with self._lock:
            return tuple(self._snapshot(token, now) for token in self._tokens)

    def _snapshot(self, token: str, now: datetime) -> TokenSnapshot:
        state = self._states[token]
        key = self._key(token)
        status = state.status
        if status is TokenStatus.COOLING and (state.until is None or state.until <= now):
            status = TokenStatus.ACTIVE
        budgets = {r: b for (k, r), b in self._budgets.items() if k == key}
        return TokenSnapshot(
            token_id=token_id(token),
            account=key if self._accounts is not None else "unknown",
            status=status,
            until=state.until if status is TokenStatus.COOLING else None,
            reason=state.reason,
            requests=state.requests,
            waited_seconds=state.waited_seconds,
            units_done=state.units_done,
            errors=dict(state.errors),
            remaining={r: b.remaining for r, b in budgets.items()},
            resets={r: b.reset_at for r, b in budgets.items()},
        )

    def _lane_tokens(self) -> dict[str, tuple[str, ...]]:
        lanes: dict[str, list[str]] = {}
        for token in self._tokens:
            lanes.setdefault(self._key(token), []).append(token)
        return {lane: tuple(tokens) for lane, tokens in lanes.items()}

    def _lane_live_token(self, lane: str) -> str | None:
        for token in self._lane_tokens().get(lane, ()):
            if self._states[token].status is not TokenStatus.DISABLED:
                return token
        return None

    def _say(self, message: str) -> None:
        if self._notify is not None:
            self._notify(message)


class PoolLanes:
    """``LaneSource`` sobre um ``TokenPool``: as pistas são as contas do pool."""

    def __init__(self, pool: TokenPool) -> None:
        self._pool = pool

    def lanes(self) -> tuple[str, ...]:
        return self._pool.lanes()

    def bind(self, lane: str) -> None:
        self._pool.bind(lane)

    def alive(self, lane: str) -> bool:
        return self._pool.lane_token(lane) is not None

    def ready_at(self, lane: str, now: datetime) -> datetime | None:
        return self._pool.lane_ready_at(lane, now)

    def label(self, lane: str) -> str:
        return self._pool.lane_label(lane)

    def unit_done(self, lane: str) -> None:
        token = self._pool.lane_token(lane)
        if token is not None:
            self._pool.count_unit(token)
