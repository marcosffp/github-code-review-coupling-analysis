"""Codec de booleanos gravados como ``0`` ou ``1``."""

from types import MappingProxyType

from revarq.domain.errors import ContractViolation

__all__ = ["FlagCodec"]

_DECODED = MappingProxyType({"1": True, "0": False})


class FlagCodec:
    def encode(self, value: bool) -> str:
        return "1" if value else "0"

    def decode(self, raw: str) -> bool:
        if raw not in _DECODED:
            raise ContractViolation(f"invalid flag: {raw!r} (expected 0 or 1)")
        return _DECODED[raw]
