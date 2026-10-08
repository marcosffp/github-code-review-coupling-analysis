"""Configuração tipada da seção ``[bots]``."""

from dataclasses import dataclass

from revarq.domain.errors import ConfigurationError

__all__ = ["BotsConfig"]


@dataclass(frozen=True, slots=True)
class BotsConfig:
    extra_logins: tuple[str, ...]
    ai_agent_logins: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_logins("extra_logins", self.extra_logins)
        _require_logins("ai_agent_logins", self.ai_agent_logins)


def _require_logins(name: str, logins: tuple[str, ...]) -> None:
    seen: set[str] = set()
    for position, login in enumerate(logins):
        _require_login(name, login)
        _require_new(name, position, login, seen)


def _require_login(name: str, login: str) -> None:
    if not login or login != login.strip() or any(char.isspace() for char in login):
        raise ConfigurationError(
            f"bots.{name} entries must be non-blank logins without whitespace: {login!r}"
        )


def _require_new(name: str, position: int, login: str, seen: set[str]) -> None:
    key = login.lower()
    if key in seen:
        raise ConfigurationError(
            f"bots.{name}[{position}] is a duplicate (case-insensitive): {login!r}"
        )
    seen.add(key)
