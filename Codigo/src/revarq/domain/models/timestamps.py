"""Datas do contrato: sempre UTC, ISO 8601 com sufixo ``Z``."""

import re
from datetime import UTC, datetime

from revarq.domain.errors import ContractViolation

__all__ = ["parse_utc_iso", "require_aware", "to_utc_iso"]

_UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
_UTC_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


def require_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ContractViolation(f"{field_name} must be timezone-aware")


def to_utc_iso(value: datetime) -> str:
    require_aware(value, "timestamp")
    return value.astimezone(UTC).strftime(_UTC_FORMAT)


def parse_utc_iso(raw: str) -> datetime:
    if _UTC_PATTERN.fullmatch(raw) is None:
        raise ContractViolation(f"invalid UTC timestamp: {raw!r}")
    try:
        parsed = datetime.strptime(raw, _UTC_FORMAT)  # noqa: DTZ007
    except ValueError as error:
        raise ContractViolation(f"invalid UTC timestamp: {raw!r}") from error
    return parsed.replace(tzinfo=UTC)
