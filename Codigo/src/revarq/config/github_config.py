"""Configuração tipada da seção ``[github]``."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from urllib.parse import urlsplit

from revarq.domain.errors import ConfigurationError
from revarq.domain.models.language import Language

__all__ = ["DEFAULT_MAX_OUTAGE_SECONDS", "GitHubConfig", "GitHubStrategies", "GitHubStrategy"]

DEFAULT_MAX_OUTAGE_SECONDS = 21_600  # 6 h

_MAX_PAGE_SIZE = 100


class GitHubStrategy(StrEnum):
    GRAPHQL = "graphql"
    REST = "rest"


@dataclass(frozen=True, slots=True)
class GitHubStrategies:
    repository_search: GitHubStrategy
    repository_info: GitHubStrategy
    releases: GitHubStrategy
    pull_requests: GitHubStrategy


@dataclass(frozen=True, slots=True)
class GitHubConfig:
    tokens_env: str
    api_url: str
    graphql_url: str
    rate_limit_floor: int
    max_retries: int
    max_rate_limit_waits: int
    timeout_seconds: float
    pull_request_page_size: int
    strategies: GitHubStrategies
    manifest_files: Mapping[Language, tuple[str, ...]]
    max_outage_seconds: int = DEFAULT_MAX_OUTAGE_SECONDS
    disabled_tokens: tuple[str, ...] = ()
    max_lanes: int = 0

    def __post_init__(self) -> None:
        _require_text("github.tokens_env", self.tokens_env)
        _require_https("github.api_url", self.api_url)
        _require_https("github.graphql_url", self.graphql_url)
        _require_minimum("github.rate_limit_floor", self.rate_limit_floor, 0)
        _require_minimum("github.max_retries", self.max_retries, 0)
        _require_minimum("github.max_rate_limit_waits", self.max_rate_limit_waits, 0)
        _require_minimum("github.max_outage_seconds", self.max_outage_seconds, 0)
        _require_minimum("github.max_lanes", self.max_lanes, 0)
        object.__setattr__(self, "disabled_tokens", tuple(self.disabled_tokens))
        _require_page_size(self.pull_request_page_size)
        _require_positive_timeout(self.timeout_seconds)
        _require_manifests(self.manifest_files)
        object.__setattr__(self, "manifest_files", MappingProxyType(dict(self.manifest_files)))


def _require_text(key: str, value: str) -> None:
    if not value.strip():
        raise ConfigurationError(f"{key} must not be blank")


def _require_https(key: str, url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.netloc:
        raise ConfigurationError(f"{key} must be an https:// URL with a host")


def _require_minimum(key: str, value: int, minimum: int) -> None:
    if value < minimum:
        raise ConfigurationError(f"{key} must be at least {minimum}")


def _require_page_size(value: int) -> None:
    if not 1 <= value <= _MAX_PAGE_SIZE:
        raise ConfigurationError(
            f"github.pull_request_page_size must be between 1 and {_MAX_PAGE_SIZE}"
        )


def _require_positive_timeout(value: float) -> None:
    if not math.isfinite(value) or value <= 0:
        raise ConfigurationError("github.timeout_seconds must be a finite number greater than 0")


def _require_manifests(manifests: Mapping[Language, tuple[str, ...]]) -> None:
    for language in Language:
        _require_language_manifests(language, manifests.get(language))


def _require_language_manifests(language: Language, names: tuple[str, ...] | None) -> None:
    key = f"github.manifest_files.{language.value}"
    if not names:
        raise ConfigurationError(f"{key} must list at least one file name")
    for name in names:
        _require_plain_name(key, name)
    _require_unique(key, names)


def _require_plain_name(key: str, name: str) -> None:
    if (
        not name.strip()
        or name != name.strip()
        or name in {".", ".."}
        or "/" in name
        or "\\" in name
    ):
        raise ConfigurationError(
            f"{key} entries must be plain file names without blanks or path separators: {name!r}"
        )


def _require_unique(key: str, names: tuple[str, ...]) -> None:
    seen: set[str] = set()
    for name in names:
        if name in seen:
            raise ConfigurationError(f"{key} has a duplicate entry: {name!r}")
        seen.add(name)
