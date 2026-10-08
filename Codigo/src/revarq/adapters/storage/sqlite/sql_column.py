"""Tipo SQL e conversão de uma coluna do contrato, derivados do codec da coluna.

O registro continua passando por ``Schema.encode``/``Schema.decode``: a célula de texto é
convertida para o valor SQL na gravação e de volta na leitura. Assim as regras de formato do
contrato (casas decimais, datas UTC, enums) valem igual nos dois adaptadores.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass

from revarq.adapters.storage.codecs.decimal_codec import DecimalCodec
from revarq.adapters.storage.codecs.flag_codec import FlagCodec
from revarq.adapters.storage.codecs.integer_codec import IntegerCodec
from revarq.adapters.storage.codecs.text_list_codec import TextListCodec
from revarq.adapters.storage.column import Column
from revarq.domain.errors import ContractViolation

__all__ = ["SqlColumn", "sql_column"]

_LIST_SEPARATOR = ";"


@dataclass(frozen=True, slots=True)
class SqlColumn:
    """Coluna SQL: nome, tipo e as duas conversões entre célula de texto e valor SQL."""

    name: str
    sql_type: str
    optional: bool
    to_sql: Callable[[str], object]
    from_sql: Callable[[object], str]

    @property
    def definition(self) -> str:
        null = "" if self.optional else " NOT NULL"
        return f'"{self.name}" {self.sql_type}{null}'

    def store(self, cell: str) -> object:
        """Valor a gravar; célula vazia de coluna opcional vira ``NULL``."""
        if self.optional and cell == "":
            return None
        return self.to_sql(cell)

    def load(self, value: object) -> str:
        """Célula de texto a partir do valor lido (``NULL`` vira célula vazia)."""
        if value is None:
            if self.optional:
                return ""
            raise ContractViolation(f"column {self.name!r} is required but stored as NULL")
        return self.from_sql(value)


def sql_column(column: Column[object]) -> SqlColumn:
    """Deriva a coluna SQL pelo tipo do codec; tipos desconhecidos ficam como texto."""
    codec = column.codec
    if isinstance(codec, IntegerCodec | FlagCodec):
        return _build(column, "INTEGER", int, str)
    if isinstance(codec, DecimalCodec):
        return _build(column, "REAL", float, lambda value: codec.encode(float(str(value))))
    if isinstance(codec, TextListCodec):
        return _build(column, "TEXT", _list_to_json, _json_to_list)
    return _build(column, "TEXT", str, str)


def _build(
    column: Column[object],
    sql_type: str,
    to_sql: Callable[[str], object],
    from_sql: Callable[[object], str],
) -> SqlColumn:
    return SqlColumn(column.name, sql_type, column.optional, to_sql, from_sql)


def _list_to_json(cell: str) -> str:
    items = cell.split(_LIST_SEPARATOR) if cell else []
    return json.dumps(items, ensure_ascii=False)


def _json_to_list(value: object) -> str:
    return _LIST_SEPARATOR.join(json.loads(str(value)))
