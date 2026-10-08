"""Codec de ``Language`` que recusa o Java com a explicação do protocolo."""

from revarq.adapters.storage.codecs.enum_codec import EnumCodec
from revarq.domain.errors import ContractViolation
from revarq.domain.models.language import Language

__all__ = ["LanguageCodec"]

_JAVA_REMOVED = (
    "Java is no longer supported (protocol L15/D1: the Java extractor was removed from the "
    "study); this file comes from the pilot collection, so recollect into a new data_dir"
)


class LanguageCodec:
    """Como ``EnumCodec(Language)``, mas um dado de ``java`` explica que o Java saiu."""

    def __init__(self) -> None:
        self._enum = EnumCodec(Language)

    def encode(self, value: Language) -> str:
        return self._enum.encode(value)

    def decode(self, raw: str) -> Language:
        if raw.strip().lower() == "java":
            raise ContractViolation(f"invalid Language: {raw!r}: {_JAVA_REMOVED}")
        return self._enum.decode(raw)
