"""Linha de ``nao_resolvidos_Pn``: imports sem arquivo de um snapshot, por tipo (protocolo 7.8)."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.import_edges import UnresolvedKind
from revarq.domain.models.invariants import require_non_blank, require_non_negative
from revarq.domain.models.repo_id import RepoId

__all__ = ["UnresolvedImportRecord"]


@dataclass(frozen=True, slots=True)
class UnresolvedImportRecord:
    """Quantos imports de um tipo não viraram aresta no snapshot, com alguns exemplos.

    ``count`` conta pares distintos (arquivo de origem, especificador) de arquivos que têm
    módulo. ``examples`` são especificadores distintos, em número que não passa de ``count``.
    A linha existe mesmo com ``count`` zero: ela é o registro de que o log foi gerado (L14).
    """

    repo_id: RepoId
    window: int
    kind: UnresolvedKind
    count: int
    examples: tuple[str, ...]

    def __post_init__(self) -> None:
        if isinstance(self.window, bool) or self.window < 1:
            raise ContractViolation(f"snapshot window must be >= 1, got {self.window}")
        require_non_negative(self.count, "count")
        object.__setattr__(self, "examples", tuple(self.examples))
        for example in self.examples:
            require_non_blank(example, "example")
        if len(self.examples) > self.count:
            raise ContractViolation(
                f"{self.kind.value}: {len(self.examples)} example(s) for a count of {self.count}"
            )
