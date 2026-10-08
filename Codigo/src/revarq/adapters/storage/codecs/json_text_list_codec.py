"""Codec de listas de texto livre, gravadas como uma lista JSON (qualquer caractere é válido)."""

import json

from revarq.domain.errors import ContractViolation

__all__ = ["JsonTextListCodec"]


class JsonTextListCodec:
    """Usado onde o item é texto livre (rótulos de PR), que pode conter ``;`` e aspas."""

    def encode(self, value: tuple[str, ...]) -> str:
        return json.dumps(list(value), ensure_ascii=False)

    def decode(self, raw: str) -> tuple[str, ...]:
        try:
            items = json.loads(raw)
        except json.JSONDecodeError as error:
            raise ContractViolation(f"invalid text list: {raw!r}") from error
        if not isinstance(items, list) or not all(isinstance(item, str) for item in items):
            raise ContractViolation(f"invalid text list: {raw!r}")
        return tuple(items)
