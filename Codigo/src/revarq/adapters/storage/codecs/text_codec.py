"""Codec de texto livre."""

__all__ = ["TextCodec"]


class TextCodec:
    def encode(self, value: str) -> str:
        return value

    def decode(self, raw: str) -> str:
        return raw
