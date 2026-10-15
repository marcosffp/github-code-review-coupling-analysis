"""Contagem de commits do branch padrão num intervalo, com os que não vieram de um PR."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_negative

__all__ = ["CommitCounts"]


@dataclass(frozen=True, slots=True)
class CommitCounts:
    total: int
    without_pull_request: int

    def __post_init__(self) -> None:
        require_non_negative(self.total, "total")
        require_non_negative(self.without_pull_request, "without_pull_request")
        if self.without_pull_request > self.total:
            raise ContractViolation("commits without a pull request exceed the total")

    @property
    def without_pull_request_ratio(self) -> float:
        return self.without_pull_request / self.total if self.total else 0.0
