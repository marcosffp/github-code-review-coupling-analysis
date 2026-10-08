"""Leitura tipada de payloads JSON do GitHub, com o caminho do campo no erro."""

import datetime as dt
from collections.abc import Mapping
from typing import Self

from revarq.domain.errors import ContractViolation, PermanentError
from revarq.domain.models.timestamps import parse_utc_iso

__all__ = ["JsonObject", "JsonReader"]

type JsonObject = Mapping[str, object]


class JsonReader:
    def __init__(self, value: JsonObject, path: str = "$") -> None:
        self._value = value
        self._path = path

    @property
    def path(self) -> str:
        return self._path

    def has(self, key: str) -> bool:
        """Diz se a chave existe (mesmo com ``null``); serve a campos que podem faltar."""
        return key in self._value

    def string(self, key: str) -> str:
        return self._require_string(key, self._raw(key))

    def optional_string(self, key: str) -> str | None:
        raw = self._raw_or_none(key)
        return None if raw is None else self._require_string(key, raw)

    def integer(self, key: str) -> int:
        raw = self._raw(key)
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise self._wrong_type(key, "an integer", raw)
        return raw

    def optional_integer(self, key: str) -> int | None:
        raw = self._raw_or_none(key)
        if raw is None:
            return None
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise self._wrong_type(key, "an integer", raw)
        return raw

    def boolean(self, key: str) -> bool:
        raw = self._raw(key)
        if not isinstance(raw, bool):
            raise self._wrong_type(key, "a boolean", raw)
        return raw

    def datetime(self, key: str) -> dt.datetime:
        return self._parse_datetime(key, self.string(key))

    def optional_datetime(self, key: str) -> dt.datetime | None:
        raw = self.optional_string(key)
        return None if raw is None else self._parse_datetime(key, raw)

    def child(self, key: str) -> Self:
        return self._as_reader(key, self._raw(key))

    def optional_child(self, key: str) -> Self | None:
        raw = self._raw_or_none(key)
        return None if raw is None else self._as_reader(key, raw)

    def children(self, key: str) -> tuple[Self, ...]:
        raw = self._raw(key)
        if not isinstance(raw, list):
            raise self._wrong_type(key, "a list", raw)
        return tuple(self._as_reader(f"{key}[{index}]", item) for index, item in enumerate(raw))

    def _raw(self, key: str) -> object:
        raw = self._raw_or_none(key)
        if raw is None:
            raise PermanentError(f"{self._path}.{key}: unexpected null")
        return raw

    def _raw_or_none(self, key: str) -> object | None:
        """Só um ``null`` explícito dá ``None``; campo ausente é erro."""
        if key not in self._value:
            raise PermanentError(f"{self._path}.{key}: missing field")
        return self._value[key]

    def _require_string(self, key: str, raw: object) -> str:
        if not isinstance(raw, str):
            raise self._wrong_type(key, "a string", raw)
        return raw

    def _as_reader(self, key: str, raw: object) -> Self:
        if not isinstance(raw, Mapping):
            raise self._wrong_type(key, "an object", raw)
        return type(self)(raw, f"{self._path}.{key}")

    def _parse_datetime(self, key: str, raw: str) -> dt.datetime:
        try:
            return parse_utc_iso(raw)
        except ContractViolation as error:
            raise PermanentError(f"{self._path}.{key}: {error}") from error

    def _wrong_type(self, key: str, expected: str, raw: object) -> PermanentError:
        return PermanentError(f"{self._path}.{key}: expected {expected}, got {type(raw).__name__}")
