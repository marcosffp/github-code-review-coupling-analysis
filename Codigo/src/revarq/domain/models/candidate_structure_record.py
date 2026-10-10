"""Linha de ``candidatos_estrutura``: o resultado do piloto estrutural de um candidato."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import (
    require_non_blank,
    require_non_negative,
    require_unit_interval,
)
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId

__all__ = ["CandidateStructureRecord"]


@dataclass(frozen=True, slots=True)
class CandidateStructureRecord:
    """Medidas do candidato e o veredito; sem medidas só ``detail`` (a falha) existe.

    ``unresolved_ratio`` e ``edge_coverage`` ficam vazios na linguagem a que não se aplicam (e
    ``unresolved_ratio`` também quando há não resolvidos sem nenhuma aresta medida).
    """

    repo_id: RepoId
    language: Language
    passed: bool
    detail: str
    module_count: int | None
    largest_module_share: float | None
    cross_edge_share: float | None
    retained_share: float | None
    edge_coverage: float | None
    unresolved_ratio: float | None
    extraction_seconds: float | None
    diff_agreement: float | None

    def __post_init__(self) -> None:
        require_non_blank(self.detail, "detail")
        measured = self.module_count is not None
        always = (
            self.largest_module_share,
            self.cross_edge_share,
            self.retained_share,
            self.extraction_seconds,
            self.diff_agreement,
        )
        if any(value is None for value in always) == measured:
            raise ContractViolation(
                f"{self.repo_id.value}: measures are all present or all absent (failure)"
            )
        if not measured and self.passed:
            raise ContractViolation(f"{self.repo_id.value}: a candidate without measures failed")
        self._require_valid_numbers()

    def _require_valid_numbers(self) -> None:
        if self.module_count is not None:
            require_non_negative(self.module_count, "module_count")
        if self.extraction_seconds is not None:
            require_non_negative(self.extraction_seconds, "extraction_seconds")
        for name in (
            "largest_module_share",
            "cross_edge_share",
            "retained_share",
            "edge_coverage",
            "diff_agreement",
        ):
            value = getattr(self, name)
            if value is not None:
                require_unit_interval(value, name)
        if self.unresolved_ratio is not None:
            require_non_negative(self.unresolved_ratio, "unresolved_ratio")
