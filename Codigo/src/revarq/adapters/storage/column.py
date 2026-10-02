"""Coluna do contrato: liga um atributo do registro a uma célula."""

from dataclasses import dataclass

from revarq.adapters.storage.codecs.codec import Codec
from revarq.domain.errors import ContractViolation

__all__ = ["Column"]

_EMPTY_CELL = ""


@dataclass(frozen=True, slots=True)
class Column[T]:
    """Liga um atributo do registro a uma coluna do contrato.

    Colunas de lista devem ser obrigatórias: lista vazia é gravada como célula vazia.
    """

    name: str
    attribute: str
    codec: Codec[T]
    optional: bool = False

    def encode_from(self, record: object) -> str:
        value = getattr(record, self.attribute)
        if value is None:
            return self._encode_missing()
        return self.codec.encode(value)

    def decode(self, raw: str) -> T | None:
        if raw == _EMPTY_CELL and self.optional:
            return None
        return self.codec.decode(raw)

    def _encode_missing(self) -> str:
        if self.optional:
            return _EMPTY_CELL
        raise ContractViolation(f"column {self.name!r} is required but the value is missing")
