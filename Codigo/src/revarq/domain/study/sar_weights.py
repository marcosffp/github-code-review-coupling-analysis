"""Pesos do nível de atividade de revisão (SAR, de 0 a 1) e a justificativa de cada um.

O SAR de um PR é a média ponderada dos ranks percentis de quatro fatores (v1.3, 6.3). A
orientação do professor é que cada fator tenha peso declarado, com o motivo: fatos que acontecem
muito (comentários) podem sobressair aos que acontecem pouco (iterações depois do review), e o
peso é o que compensa isso de forma explícita e auditável.

Os pesos são valores [P]: congelam com o ``revarq.toml`` e não mudam depois do primeiro pedido da
coleta. A média simples (0,25 para cada) fica como sensibilidade pré-declarada.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from revarq.domain.errors import ContractViolation

__all__ = [
    "DEFAULT_SAR_WEIGHTS",
    "EQUAL_SAR_WEIGHTS",
    "SAR_FACTORS",
    "SarWeights",
]

SAR_FACTORS: Final = ("comments", "iterations", "coverage", "reviewers")
"""Os quatro fatores: ``c_pr``, ``i_pr``, ``a_pr`` e ``n_pr`` do documento."""

_TOLERANCE: Final = 1e-9


@dataclass(frozen=True, slots=True)
class SarWeights:
    """Um peso e uma justificativa por fator; os pesos somam 1 e a justificativa não é vazia.

    O peso zero é permitido (o fator sai do índice), mas continua exigindo a justificativa: tirar
    um fator também é uma escolha que precisa de motivo.
    """

    comments: float
    iterations: float
    coverage: float
    reviewers: float
    justifications: Mapping[str, str]

    def __post_init__(self) -> None:
        for factor in SAR_FACTORS:
            weight = getattr(self, factor)
            if isinstance(weight, bool) or not math.isfinite(weight) or not 0 <= weight <= 1:
                raise ContractViolation(f"SAR weight of {factor} must be within [0, 1]")
            if not self.justifications.get(factor, "").strip():
                raise ContractViolation(f"SAR weight of {factor} needs a justification")
        unknown = set(self.justifications) - set(SAR_FACTORS)
        if unknown:
            raise ContractViolation(f"justification for an unknown SAR factor: {sorted(unknown)}")
        total = sum(self.as_tuple())
        if not math.isclose(total, 1.0, abs_tol=_TOLERANCE):
            raise ContractViolation(f"SAR weights must sum to 1, got {total}")
        object.__setattr__(self, "justifications", MappingProxyType(dict(self.justifications)))

    def as_tuple(self) -> tuple[float, float, float, float]:
        """Os pesos na ordem de ``SAR_FACTORS``."""
        return (self.comments, self.iterations, self.coverage, self.reviewers)

    def __hash__(self) -> int:
        return hash((self.as_tuple(), tuple(sorted(self.justifications.items()))))


DEFAULT_SAR_WEIGHTS: Final = SarWeights(
    comments=0.30,
    iterations=0.15,
    coverage=0.30,
    reviewers=0.25,
    justifications={
        "comments": (
            "Volume de discussão por arquivo de produção: o vestígio mais direto de que alguém "
            "examinou a mudança. É também o que mais acontece e o mais fácil de inflar (um "
            "revisor prolixo, uma conversa de ida e volta), por isso fica em 0,30 e não mais."
        ),
        "iterations": (
            "Commits depois do primeiro review por dia aberto: mostra que a revisão mexeu no "
            "código. É o fator mais ruidoso (o autor também empurra commits por conta própria, "
            "e um rebase reescreve committed_at) e é zero na maioria dos PRs, então discrimina "
            "pouco: 0,15."
        ),
        "coverage": (
            "Fração dos arquivos de produção com comentário inline: mede a amplitude do exame. "
            "É limitada a [0, 1] por definição e não cresce com a quantidade de comentários nem "
            "com rebase: 0,30."
        ),
        "reviewers": (
            "Revisores humanos distintos: olhares independentes sobre a mesma mudança. Em "
            "repositórios pequenos reflete mais o tamanho da equipe do que o cuidado da "
            "revisão, e quase todo PR tem 0 ou 1 revisor: 0,25."
        ),
    },
)

EQUAL_SAR_WEIGHTS: Final = SarWeights(
    comments=0.25,
    iterations=0.25,
    coverage=0.25,
    reviewers=0.25,
    justifications=dict.fromkeys(
        SAR_FACTORS, "Sensibilidade pré-declarada: média simples, sem hierarquia entre os fatores."
    ),
)
