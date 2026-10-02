"""Codec de inteiros."""

import re

from revarq.domain.errors import ContractViolation

__all__ = ["IntegerCodec"]

_INTEGER_PATTERN = re.compile(r"-?[0-9]+")


class IntegerCodec:
    def encode(self, value: int) -> str:
        if isinstance(value, bool):
            raise ContractViolation(f"expected an integer, got boolean {value!r}")
        return str(value)

    def decode(self, raw: str) -> int:
        if _INTEGER_PATTERN.fullmatch(raw) is None:
            raise ContractViolation(f"invalid integer: {raw!r}")
        return int(raw)
