"""Estados de critério e decisões por RQ do funil v1.3 (decisão 3 e seção 3.5)."""

from dataclasses import dataclass, field
from enum import StrEnum

from revarq.domain.models.invariants import require_non_blank

__all__ = ["CriterionOutcome", "CriterionState", "Decision", "Rq"]


class CriterionState(StrEnum):
    """Falha técnica (``FALHA``) nunca vira ``REPROVA``."""

    PASSA = "PASSA"
    REPROVA = "REPROVA"
    INDETERMINADO = "INDETERMINADO"
    FALHA = "FALHA"
    FALHA_PERSISTENTE = "FALHA_PERSISTENTE"


class Decision(StrEnum):
    ELEGIVEL = "ELEGIVEL"
    NAO_ELEGIVEL = "NAO_ELEGIVEL"
    INDETERMINADO = "INDETERMINADO"
    NAO_DETERMINADO = "NAO_DETERMINADO"


class Rq(StrEnum):
    RQ1 = "RQ1"
    RQ2 = "RQ2"
    RQ3 = "RQ3"
    RQ4 = "RQ4"


@dataclass(frozen=True, slots=True)
class CriterionOutcome:
    """Resultado de um critério com o valor observado e o limiar, para o ``funil_evento``."""

    code: str
    state: CriterionState
    detail: str
    value: str | None = field(default=None, compare=False)
    threshold: str | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        require_non_blank(self.code, "code")
        require_non_blank(self.detail, "detail")
