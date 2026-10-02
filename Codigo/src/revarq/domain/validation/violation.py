"""Violação de uma regra de validação do contrato."""

from dataclasses import dataclass

from revarq.domain.models.invariants import require_non_blank

__all__ = ["Violation"]


@dataclass(frozen=True, slots=True)
class Violation:
    rule: str
    file: str
    key: str
    message: str

    def __post_init__(self) -> None:
        require_non_blank(self.rule, "rule")
        require_non_blank(self.file, "file")
        require_non_blank(self.key, "key")
        require_non_blank(self.message, "message")
