"""Codec genérico para enums de texto do domínio."""

from enum import StrEnum

from revarq.domain.errors import ContractViolation

__all__ = ["EnumCodec"]


class EnumCodec[E: StrEnum]:
    def __init__(self, enum_type: type[E]) -> None:
        self._enum_type = enum_type

    def encode(self, value: E) -> str:
        return value.value

    def decode(self, raw: str) -> E:
        try:
            return self._enum_type(raw)
        except ValueError as error:
            raise ContractViolation(f"invalid {self._enum_type.__name__}: {raw!r}") from error
