"""Uma gravação de uma tabela dentro de uma unidade de gravação (``write_unit``)."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from revarq.adapters.storage.column import Column
from revarq.adapters.storage.schema import Schema
from revarq.domain.errors import ContractViolation

__all__ = ["UnitWrite"]


@dataclass(frozen=True, slots=True)
class UnitWrite[R]:
    """Troca, na tabela de ``schema``, as linhas do escopo por ``records``.

    ``scope`` liga atributos do registro a valores (por exemplo ``repo_id`` e ``pr_id``): as
    linhas que casam com todos eles são removidas e ``records`` é inserido. Cada registro
    precisa estar dentro do escopo, para o que se grava ser exatamente o que se trocou.
    Escopo vazio seria "a tabela inteira" e é recusado.
    """

    schema: Schema[R]
    scope: Mapping[str, object]
    records: tuple[R, ...]

    def __post_init__(self) -> None:
        if not self.scope:
            raise ContractViolation(f"{self.schema.name}: a unit write needs a non-empty scope")
        self._columns()
        object.__setattr__(self, "records", tuple(self.records))
        for record in self.records:
            if not self.matches(record):
                raise ContractViolation(
                    f"{self.schema.name}: a record is outside the scope {self._describe()}"
                )

    def matches(self, record: R) -> bool:
        """Verdadeiro se o registro está no escopo."""
        return all(getattr(record, attribute) == value for attribute, value in self.scope.items())

    def scope_cells(self) -> dict[str, str]:
        """O escopo como células do contrato, por nome de coluna (para o SQL)."""
        columns = self._columns()
        return {
            columns[attribute].name: columns[attribute].codec.encode(value)
            for attribute, value in self.scope.items()
        }

    def _columns(self) -> dict[str, Column[Any]]:
        by_attribute = {column.attribute: column for column in self.schema.columns}
        unknown = sorted(set(self.scope) - set(by_attribute))
        if unknown:
            raise ContractViolation(f"{self.schema.name}: unknown scope attribute(s) {unknown}")
        return by_attribute

    def _describe(self) -> str:
        return ", ".join(f"{attribute}={value}" for attribute, value in self.scope.items())
