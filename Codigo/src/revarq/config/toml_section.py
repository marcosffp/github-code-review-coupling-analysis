"""Leitura tipada de seções TOML, com erros que apontam a chave exata."""

import re
import tomllib
from collections.abc import Mapping
from contextlib import suppress
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path
from typing import Self

from revarq.domain.errors import ConfigurationError
from revarq.domain.models.member import Member

__all__ = ["TomlSection"]

_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class TomlSection:
    def __init__(self, path: str, values: Mapping[str, object]) -> None:
        self._path = path
        self._values = values

    @classmethod
    def load(cls, file: Path) -> Self:
        try:
            with file.open("rb") as handle:
                values = tomllib.load(handle)
        except FileNotFoundError as error:
            raise ConfigurationError(f"configuration file not found: {file}") from error
        except tomllib.TOMLDecodeError as error:
            raise ConfigurationError(f"invalid TOML in {file}: {error}") from error
        except (OSError, UnicodeDecodeError) as error:
            raise ConfigurationError(f"cannot read configuration file {file}: {error}") from error
        return cls("", values)

    def has(self, key: str) -> bool:
        return key in self._values

    def key_names(self) -> tuple[str, ...]:
        return tuple(self._values)

    def section(self, key: str) -> Self:
        value = self._require(key)
        if not isinstance(value, dict):
            raise self._type_error(key, "a table")
        return type(self)(self._qualified(key), value)

    def string(self, key: str) -> str:
        value = self._require(key)
        if not isinstance(value, str):
            raise self._type_error(key, "a string")
        return value

    def integer(self, key: str) -> int:
        value = self._require(key)
        if isinstance(value, bool) or not isinstance(value, int):
            raise self._type_error(key, "an integer")
        return value

    def boolean(self, key: str) -> bool:
        value = self._require(key)
        if not isinstance(value, bool):
            raise self._type_error(key, "a boolean")
        return value

    def number(self, key: str) -> float:
        value = self._require(key)
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise self._type_error(key, "a number")
        return float(value)

    def iso_date(self, key: str) -> date:
        """Data ISO (``AAAA-MM-DD``), como texto ou como data nativa do TOML (sem hora)."""
        value = self._require(key)
        if isinstance(value, date) and not isinstance(value, datetime):
            return value
        if isinstance(value, str) and _ISO_DATE.fullmatch(value):
            with suppress(ValueError):  # mês ou dia inexistente
                return date.fromisoformat(value)
        raise self._type_error(key, "an ISO date (YYYY-MM-DD)")

    def string_list(self, key: str) -> tuple[str, ...]:
        value = self._require(key)
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise self._type_error(key, "a list of strings")
        return tuple(value)

    def number_list(self, key: str) -> tuple[float, ...]:
        value = self._require(key)
        numbers = isinstance(value, list) and all(
            isinstance(item, int | float) and not isinstance(item, bool) for item in value
        )
        if not isinstance(value, list) or not numbers:
            raise self._type_error(key, "a list of numbers")
        return tuple(float(item) for item in value)

    def choice[E: StrEnum](self, key: str, enum_type: type[E]) -> E:
        raw = self.string(key)
        try:
            return enum_type(raw)
        except ValueError as error:
            allowed = ", ".join(member.value for member in enum_type)
            raise ConfigurationError(f"{self._qualified(key)} must be one of: {allowed}") from error

    def member(self, key: str) -> Member:
        """Um nome de integrante válido (veja ``Member``)."""
        return self._member_named(key, self.string(key))

    def members(self, key: str) -> tuple[Member, ...]:
        """Lista de nomes de integrantes válidos, sem repetição e em ordem."""
        names = self.string_list(key)
        parsed = tuple(self._member_named(key, name) for name in names)
        if len(set(parsed)) != len(parsed):
            raise ConfigurationError(f"{self._qualified(key)} must not repeat names")
        return parsed

    def _member_named(self, key: str, name: str) -> Member:
        try:
            return Member(name)
        except ValueError as error:
            raise ConfigurationError(f"{self._qualified(key)}: {error}") from error

    def _require(self, key: str) -> object:
        if key not in self._values:
            raise ConfigurationError(f"missing configuration key: {self._qualified(key)}")
        return self._values[key]

    def _qualified(self, key: str) -> str:
        return f"{self._path}.{key}" if self._path else key

    def _type_error(self, key: str, expected: str) -> ConfigurationError:
        return ConfigurationError(f"{self._qualified(key)} must be {expected}")
