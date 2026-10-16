"""Leitura dos cabeçalhos e do corpo que indicam rate limit do GitHub."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from revarq.adapters.github.http.http_types import HttpResponse
from revarq.domain.errors import PermanentError

__all__ = [
    "RateLimitStatus",
    "has_rate_limited_error",
    "is_rate_limited",
    "is_secondary_message",
    "is_secondary_rate_limit",
    "rate_limit_status",
    "retry_after_seconds",
]

_REMAINING: Final = "x-ratelimit-remaining"
_RESET: Final = "x-ratelimit-reset"
_LIMIT: Final = "x-ratelimit-limit"
_RETRY_AFTER: Final = "retry-after"
_SECONDARY_MARKER: Final = "secondary rate limit"
_RATE_LIMITED_TYPE: Final = "RATE_LIMITED"
_HTTP_OK: Final = 200
_LIMIT_STATUSES: Final = frozenset({403, 429})


@dataclass(frozen=True)
class RateLimitStatus:
    remaining: int
    reset_at: datetime
    limit: int | None = None


def _parse_count(name: str, raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as error:
        raise PermanentError(f"invalid {name} header: {raw!r}") from error
    if value < 0:
        raise PermanentError(f"invalid {name} header: {raw!r}")
    return value


def _parse_reset(raw: str) -> datetime:
    try:
        return datetime.fromtimestamp(int(raw), UTC)
    except (ValueError, OverflowError, OSError) as error:
        raise PermanentError(f"invalid {_RESET} header: {raw!r}") from error


def rate_limit_status(response: HttpResponse) -> RateLimitStatus | None:
    remaining = response.header(_REMAINING)
    reset = response.header(_RESET)
    if remaining is None or reset is None:
        return None
    limit = response.header(_LIMIT)
    return RateLimitStatus(
        remaining=_parse_count(_REMAINING, remaining),
        reset_at=_parse_reset(reset),
        limit=None if limit is None else _parse_count(_LIMIT, limit),
    )


def retry_after_seconds(response: HttpResponse) -> float | None:
    raw = response.header(_RETRY_AFTER)
    if raw is None:
        return None
    try:
        seconds = float(raw)
    except ValueError as error:
        raise PermanentError(f"invalid {_RETRY_AFTER} header: {raw!r}") from error
    if not math.isfinite(seconds) or seconds < 0:
        raise PermanentError(f"invalid {_RETRY_AFTER} header: {raw!r}")
    return seconds


def _json_object_or_none(response: HttpResponse) -> Mapping[str, object] | None:
    try:
        return response.json()
    except PermanentError:
        return None


def _budget_exhausted(response: HttpResponse) -> bool:
    status = rate_limit_status(response)
    return status is not None and status.remaining == 0


def is_secondary_rate_limit(response: HttpResponse) -> bool:
    """403/429 cuja mensagem cita o rate limit secundário (sem depender de `retry-after`)."""
    if response.status not in _LIMIT_STATUSES:
        return False
    body = _json_object_or_none(response)
    message = None if body is None else body.get("message")
    return isinstance(message, str) and _SECONDARY_MARKER in message.lower()


def has_rate_limited_error(response: HttpResponse) -> bool:
    body = _json_object_or_none(response)
    errors = None if body is None else body.get("errors")
    if not isinstance(errors, list):
        return False
    return any(isinstance(e, dict) and e.get("type") == _RATE_LIMITED_TYPE for e in errors)


def is_secondary_message(response: HttpResponse) -> bool:
    """200 que traz só a mensagem de limite secundário, sem ``data`` (o GitHub as envia assim)."""
    body = _json_object_or_none(response)
    if body is None or "data" in body:
        return False
    message = body.get("message")
    return isinstance(message, str) and _SECONDARY_MARKER in message.lower()


def is_rate_limited(response: HttpResponse) -> bool:
    if response.status in _LIMIT_STATUSES:
        return (
            _budget_exhausted(response)
            or retry_after_seconds(response) is not None
            or is_secondary_rate_limit(response)
        )
    if response.status == _HTTP_OK:
        return (
            _budget_exhausted(response) and has_rate_limited_error(response)
        ) or is_secondary_message(response)
    return False
