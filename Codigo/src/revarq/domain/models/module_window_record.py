"""Linha de ``modulo_janela_Pn`` (protocolo 6.3, RQ4): fronteira de um módulo numa janela."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import (
    require_finite,
    require_non_blank,
    require_non_negative,
)
from revarq.domain.models.repo_id import RepoId

__all__ = ["ModuleWindowRecord"]


@dataclass(frozen=True, slots=True)
class ModuleWindowRecord:
    """Contagem de arestas de fronteira de um módulo no snapshot de uma janela fixa.

    ``boundary`` (``b``) é o número de arestas ``entre`` que entram ou saem do módulo no
    snapshot; cada aresta conta 1 para o módulo de origem e 1 para o de destino.
    ``previous_window`` é a janela anterior **com snapshot** (janelas sem snapshot são
    puladas); a primeira janela com snapshot não tem anterior, e então ``previous_boundary`` e
    os três crescimentos ficam vazios. ``relative_growth`` também fica vazio quando
    ``previous_boundary`` é 0. Os valores são brutos: sem winsorização e sem corte de PRs.

    ``prs_touching`` conta os PRs do censo da janela, com ``status`` ``ok``, cujos módulos
    tocados incluem o módulo; ``prs_ok_in_window`` e ``prs_in_window`` são os PRs ``ok`` e
    todos os PRs do censo da janela.
    """

    repo_id: RepoId
    module: str
    window: int
    file_count: int
    previous_window: int | None
    boundary: int
    previous_boundary: int | None
    relative_growth: float | None
    absolute_growth: int | None
    growth_per_30_days: float | None
    prs_touching: int
    prs_in_window: int
    prs_ok_in_window: int

    def __post_init__(self) -> None:
        require_non_blank(self.module, "module")
        self._require_valid_window()
        for name in ("file_count", "boundary", "prs_touching", "prs_in_window", "prs_ok_in_window"):
            require_non_negative(getattr(self, name), name)
        self._require_valid_growth()
        if not self.prs_touching <= self.prs_ok_in_window <= self.prs_in_window:
            raise ContractViolation(
                f"{self._label}: PR counts must satisfy touching <= ok <= total of the window"
            )

    @property
    def _label(self) -> str:
        return f"{self.repo_id.value}/{self.module}@W{self.window}"

    def _require_valid_window(self) -> None:
        if isinstance(self.window, bool) or self.window < 1:
            raise ContractViolation(f"{self._label}: window must be >= 1")
        previous = self.previous_window
        if previous is not None and not 1 <= previous < self.window:
            raise ContractViolation(f"{self._label}: previous window must precede the window")

    def _require_valid_growth(self) -> None:
        has_previous = self.previous_window is not None
        if has_previous != (self.previous_boundary is not None):
            raise ContractViolation(f"{self._label}: previous window and previous b go together")
        if has_previous != (self.absolute_growth is not None):
            raise ContractViolation(f"{self._label}: absolute growth needs a previous window")
        if has_previous != (self.growth_per_30_days is not None):
            raise ContractViolation(f"{self._label}: growth per 30 days needs a previous window")
        previous_boundary = self.previous_boundary
        if previous_boundary is not None:
            require_non_negative(previous_boundary, "previous_boundary")
            self._require_consistent_growth(previous_boundary)
        elif self.relative_growth is not None:
            raise ContractViolation(f"{self._label}: relative growth needs a previous window")

    def _require_consistent_growth(self, previous_boundary: int) -> None:
        if self.absolute_growth != self.boundary - previous_boundary:
            raise ContractViolation(f"{self._label}: absolute growth is not b - previous b")
        if (self.relative_growth is None) != (previous_boundary == 0):
            raise ContractViolation(
                f"{self._label}: relative growth is empty if and only if previous b is 0"
            )
        for value in (self.relative_growth, self.growth_per_30_days):
            if value is not None:
                require_finite(value, "growth")
