"""Configuração tipada da seção ``[selection]``."""

from dataclasses import dataclass, fields

from revarq.domain.errors import ConfigurationError

__all__ = ["SelectionConfig"]

_MAX_SEARCH_LIMIT = 1000


@dataclass(frozen=True, slots=True)
class SelectionConfig:
    search_limit: int = 1000
    starters_per_language: int = 20
    reserves_per_language: int = 4
    releases_per_repo: int = 6
    prs_per_repo: int = 20
    delta_sample_size: int = 3
    stop_when_ready: bool = False

    def __post_init__(self) -> None:
        for field in fields(self):
            if field.name == "stop_when_ready":
                continue
            _require_minimum(f"selection.{field.name}", getattr(self, field.name), 1)
        if self.search_limit > _MAX_SEARCH_LIMIT:
            raise ConfigurationError(f"selection.search_limit must be at most {_MAX_SEARCH_LIMIT}")
        if self.starters_per_language % 2 != 0:
            raise ConfigurationError(
                "selection.starters_per_language must be even (two members per language)"
            )
        if self.releases_per_repo < 2:  # noqa: PLR2004 - uma janela precisa de duas releases
            raise ConfigurationError("selection.releases_per_repo must be at least 2")
        if self.delta_sample_size > self.prs_per_repo:
            raise ConfigurationError(
                "selection.delta_sample_size must not exceed selection.prs_per_repo"
            )
        if self.starters_per_language + self.reserves_per_language > self.search_limit:
            raise ConfigurationError(
                "selection.starters_per_language + selection.reserves_per_language "
                "must not exceed selection.search_limit"
            )


def _require_minimum(key: str, value: int, minimum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigurationError(f"{key} must be an integer")
    if value < minimum:
        raise ConfigurationError(f"{key} must be at least {minimum}")
