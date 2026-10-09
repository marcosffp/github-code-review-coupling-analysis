"""Linha de ``candidatos_rejeitados``: por que um candidato do percurso foi rejeitado."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_blank
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

__all__ = ["RejectionRecord"]


@dataclass(frozen=True, slots=True)
class RejectionRecord:
    """``criterion`` é o código que reprovou (ou ``INDISPONIVEL``/``ERRO_DADOS``); ``value`` e
    ``threshold`` são o valor medido e o limiar, quando o critério os tem. ``position`` é a
    posição (de 1) do candidato no percurso da lista embaralhada da sua linguagem."""

    repo_id: RepoId
    language: Language
    criterion: str
    value: str | None
    threshold: str | None
    position: int

    def __post_init__(self) -> None:
        require_non_blank(self.criterion, "criterion")
        if self.position < 1:
            raise ContractViolation(f"position must be at least 1, got {self.position}")
