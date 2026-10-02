"""Codec de listas de texto separadas por ``;``."""

from revarq.domain.errors import ContractViolation

__all__ = ["TextListCodec"]

_SEPARATOR = ";"


class TextListCodec:
    def encode(self, value: tuple[str, ...]) -> str:
        self._require_no_separator(value)
        self._require_non_empty_items(value)
        return _SEPARATOR.join(value)

    def decode(self, raw: str) -> tuple[str, ...]:
        if raw == "":
            return ()
        items = tuple(raw.split(_SEPARATOR))
        self._require_non_empty_items(items)
        return items

    def _require_no_separator(self, items: tuple[str, ...]) -> None:
        for item in items:
            if _SEPARATOR in item:
                raise ContractViolation(f"list item contains separator: {item!r}")

    def _require_non_empty_items(self, items: tuple[str, ...]) -> None:
        if "" in items:
            raise ContractViolation(f"list contains an empty item: {items!r}")
