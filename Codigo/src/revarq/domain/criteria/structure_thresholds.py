"""Limiares da estrutura de módulos e da extratibilidade por candidato (protocolo 5.5 e 5.6)."""

from dataclasses import dataclass, fields

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_finite, require_non_negative

__all__ = ["StructureThresholds"]

_RATIO_FIELDS = frozenset(
    {
        "max_module_share",
        "min_cross_edge_share",
        "min_retained_share",
        "min_edge_coverage",
        "min_diff_agreement",
    }
)


@dataclass(frozen=True, slots=True)
class StructureThresholds:
    """Os padrões são as propostas do protocolo; os marcados [calibrar] são configuráveis."""

    min_modules: int = 8
    max_modules: int = 60
    max_module_share: float = 0.40
    min_cross_edge_share: float = 0.20
    min_retained_share: float = 0.80
    min_edge_coverage: float = 0.90
    max_unresolved_ratio: float = 0.30
    max_extraction_seconds: float = 60.0
    min_diff_agreement: float = 0.90

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if isinstance(value, bool):
                raise ContractViolation(f"{field.name} must be a number, got bool")
            require_finite(value, field.name)
            require_non_negative(value, field.name)
            if field.name in _RATIO_FIELDS and value > 1:
                raise ContractViolation(f"{field.name} must be at most 1, got {value}")
        if self.min_modules > self.max_modules:
            raise ContractViolation("min_modules must not exceed max_modules")
