"""Resultado da avaliação de um candidato da busca (arquivo interno da etapa 1)."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import (
    require_non_negative,
    require_unit_interval,
)
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

__all__ = ["DATA_ERROR", "UNAVAILABLE", "CandidateRecord"]

UNAVAILABLE = "INDISPONIVEL"
DATA_ERROR = "ERRO_DADOS"

_PILOT_CODES = frozenset(f"C{number}" for number in range(1, 11))
_PROTOCOL_CODES = frozenset(
    {f"U{n}" for n in range(1, 7)}
    | {f"A{n}" for n in range(1, 5)}
    | {f"R{n}" for n in range(1, 5)}
    | {"M1"}
    | {"estrutura"}  # StructureCriterion.code (5.5 e 5.6)
)
_CRITERION_CODES = _PILOT_CODES | _PROTOCOL_CODES
# Resultados terminais que não são critérios de aceitação: o repositório sumiu do GitHub
# (INDISPONIVEL) ou seus dados quebram o contrato (ERRO_DADOS). Ambos rejeitam o candidato.
_VALID_FAILURES = _CRITERION_CODES | {UNAVAILABLE, DATA_ERROR}


@dataclass(frozen=True, slots=True)
class CandidateRecord:
    """Um aceito não tem critério reprovado. Um rejeitado traz o primeiro que reprovou.

    As métricas ficam vazias quando a avaliação parou antes de calculá-las.
    """

    repo_id: RepoId
    language: Language
    accepted: bool
    failed_criterion: str | None
    stable_release_count: int | None
    merged_pr_total: int | None
    reviewed_pr_ratio: float | None
    bot_pr_ratio: float | None

    def __post_init__(self) -> None:
        self._require_consistent_verdict()
        self._require_valid_counts()
        self._require_valid_ratios()

    def _require_consistent_verdict(self) -> None:
        if self.accepted and self.failed_criterion is not None:
            raise ContractViolation("accepted candidate cannot have a failed criterion")
        if not self.accepted:
            if self.failed_criterion is None:
                raise ContractViolation("rejected candidate must name the failed criterion")
            if self.failed_criterion not in _VALID_FAILURES:
                raise ContractViolation(f"unknown failed_criterion: {self.failed_criterion!r}")

    def _require_valid_counts(self) -> None:
        counts = {
            "stable_release_count": self.stable_release_count,
            "merged_pr_total": self.merged_pr_total,
        }
        for name, value in counts.items():
            if value is not None:
                require_non_negative(value, name)

    def _require_valid_ratios(self) -> None:
        ratios = {"reviewed_pr_ratio": self.reviewed_pr_ratio, "bot_pr_ratio": self.bot_pr_ratio}
        for name, value in ratios.items():
            if value is not None:
                require_unit_interval(value, name)
