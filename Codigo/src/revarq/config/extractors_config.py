"""Configuração tipada da seção ``[extractors]``."""

import math
import re
from dataclasses import dataclass
from pathlib import Path

from revarq.domain.errors import ConfigurationError

__all__ = ["DEFAULT_GIT_CONCURRENCY", "DEFAULT_GIT_RETRIES", "ExtractorsConfig"]

DEFAULT_GIT_CONCURRENCY = 2
DEFAULT_GIT_RETRIES = 3

_HEAP_PATTERN = re.compile(r"[0-9]+[mMgG]")
_VERSION_PATTERN = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")


@dataclass(frozen=True, slots=True)
class ExtractorsConfig:
    depends_jar: Path
    depends_heap: str
    java_executable: str
    dependency_cruiser_version: str
    typescript_version: str
    npx_executable: str
    git_executable: str
    command_timeout_seconds: float
    clone_timeout_seconds: float
    git_concurrency: int = DEFAULT_GIT_CONCURRENCY
    git_retries: int = DEFAULT_GIT_RETRIES

    def __post_init__(self) -> None:
        _require_matching(
            "extractors.depends_heap", self.depends_heap, _HEAP_PATTERN, "digits followed by m or g"
        )
        _require_matching(
            "extractors.dependency_cruiser_version",
            self.dependency_cruiser_version,
            _VERSION_PATTERN,
            "a MAJOR.MINOR.PATCH version",
        )
        _require_matching(
            "extractors.typescript_version",
            self.typescript_version,
            _VERSION_PATTERN,
            "a MAJOR.MINOR.PATCH version",
        )
        _require_executable("extractors.java_executable", self.java_executable)
        _require_executable("extractors.npx_executable", self.npx_executable)
        _require_executable("extractors.git_executable", self.git_executable)
        _require_positive_timeout(
            "extractors.command_timeout_seconds", self.command_timeout_seconds
        )
        _require_positive_timeout("extractors.clone_timeout_seconds", self.clone_timeout_seconds)
        _require_int_between("extractors.git_concurrency", self.git_concurrency, 1, 16)
        _require_int_between("extractors.git_retries", self.git_retries, 1, 10)


def _require_int_between(key: str, value: int, low: int, high: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ConfigurationError(f"{key} must be an integer from {low} to {high}, got {value!r}")


def _require_matching(key: str, value: str, pattern: re.Pattern[str], expected: str) -> None:
    if pattern.fullmatch(value) is None:
        raise ConfigurationError(f"{key} must be {expected}: {value!r}")


def _require_executable(key: str, value: str) -> None:
    if not value.strip() or value != value.strip():
        raise ConfigurationError(f"{key} must not be blank or have surrounding whitespace")


def _require_positive_timeout(key: str, value: float) -> None:
    if not math.isfinite(value) or value <= 0:
        raise ConfigurationError(f"{key} must be a finite number greater than 0")
