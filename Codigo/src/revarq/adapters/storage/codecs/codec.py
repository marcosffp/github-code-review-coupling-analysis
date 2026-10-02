"""Conversão entre um valor de domínio e o texto de uma célula."""

from typing import Protocol

__all__ = ["Codec"]


class Codec[T](Protocol):
    def encode(self, value: T) -> str: ...

    def decode(self, raw: str) -> T: ...
