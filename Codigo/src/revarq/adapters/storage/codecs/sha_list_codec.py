"""Codec de listas de SHA separados por ``;``."""

from revarq.domain.models.sha import Sha

__all__ = ["ShaListCodec"]

_SEPARATOR = ";"


class ShaListCodec:
    def encode(self, value: tuple[Sha, ...]) -> str:
        return _SEPARATOR.join(sha.value for sha in value)

    def decode(self, raw: str) -> tuple[Sha, ...]:
        if raw == "":
            return ()
        return tuple(Sha(part) for part in raw.split(_SEPARATOR))
