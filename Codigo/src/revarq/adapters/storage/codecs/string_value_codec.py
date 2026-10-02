"""Codec genérico para value objects com ``__str__`` e um parser."""

from collections.abc import Callable

__all__ = ["StringValueCodec"]


class StringValueCodec[T]:
    def __init__(self, parse: Callable[[str], T]) -> None:
        self._parse = parse

    def encode(self, value: T) -> str:
        return str(value)

    def decode(self, raw: str) -> T:
        return self._parse(raw)
