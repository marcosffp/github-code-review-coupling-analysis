"""Descrição declarativa de um arquivo do contrato de dados."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields, is_dataclass
from typing import Any

from revarq.adapters.storage.column import Column
from revarq.domain.errors import ContractViolation

__all__ = ["Schema"]


@dataclass(frozen=True, slots=True)
class Schema[R]:
    """Descrição declarativa de um arquivo do contrato.

    ``journal`` marca um arquivo de acréscimo: cada gravação acrescenta uma linha e, para a
    mesma chave, a última linha vale (usado no checkpoint de progresso).
    """

    name: str
    folder: str
    record_type: Callable[..., R]
    columns: tuple[Column[Any], ...]
    key: tuple[str, ...]
    journal: bool = False

    def __post_init__(self) -> None:
        self._require_unique_columns()
        self._require_known_key_columns()
        self._require_non_empty_key()
        self._require_known_attributes()

    @property
    def header(self) -> tuple[str, ...]:
        return tuple(column.name for column in self.columns)

    def encode(self, record: R) -> dict[str, str]:
        return {column.name: column.encode_from(record) for column in self.columns}

    def decode(self, row: Mapping[str, str]) -> R:
        values = {
            column.attribute: column.decode(self._cell(row, column.name)) for column in self.columns
        }
        return self.record_type(**values)

    def key_of(self, row: Mapping[str, str]) -> tuple[str, ...]:
        return tuple(self._cell(row, name) for name in self.key)

    def _require_unique_columns(self) -> None:
        if len(set(self.header)) != len(self.header):
            raise ContractViolation(f"schema {self.name!r} has duplicated columns")

    def _require_known_key_columns(self) -> None:
        unknown = sorted(set(self.key) - set(self.header))
        if unknown:
            raise ContractViolation(f"schema {self.name!r} key uses unknown columns: {unknown}")

    def _require_non_empty_key(self) -> None:
        if not self.key:
            raise ContractViolation(f"schema {self.name!r} must declare a non-empty key")

    def _require_known_attributes(self) -> None:
        if not is_dataclass(self.record_type):
            return
        known = {field.name for field in fields(self.record_type)}
        unknown = sorted(
            column.attribute for column in self.columns if column.attribute not in known
        )
        if unknown:
            raise ContractViolation(f"schema {self.name!r} uses unknown attributes: {unknown}")

    def _cell(self, row: Mapping[str, str], name: str) -> str:
        if name not in row:
            raise ContractViolation(f"schema {self.name!r} row is missing column {name!r}")
        return row[name]
