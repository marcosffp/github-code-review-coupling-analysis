"""Linha de ``repos_Pn.csv``."""

from dataclasses import dataclass

from revarq.domain.errors import ContractViolation
from revarq.domain.models.invariants import require_non_negative, require_unit_interval
from revarq.domain.models.language import Language
from revarq.domain.models.member import Member
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.repository_status import RepositoryStatus

__all__ = ["RepositoryRecord"]

_ACCEPTED_STATUSES = frozenset({RepositoryStatus.STARTER, RepositoryStatus.RESERVE})


@dataclass(frozen=True, slots=True)
class RepositoryRecord:
    repo_id: RepoId
    member: Member
    language: Language
    status: RepositoryStatus
    stable_release_count: int | None = None
    merged_pr_total: int | None = None
    reviewed_pr_ratio: float | None = None
    bot_pr_ratio: float | None = None
    module_count: int | None = None
    failed_criteria: tuple[str, ...] = ()
    draw_position: int | None = None

    @property
    def is_accepted(self) -> bool:
        return self.status in _ACCEPTED_STATUSES

    def __post_init__(self) -> None:
        self._require_valid_counts()
        self._require_valid_ratios()
        self._require_valid_draw_position()

    def _require_valid_counts(self) -> None:
        counts = {
            "stable_release_count": self.stable_release_count,
            "merged_pr_total": self.merged_pr_total,
            "module_count": self.module_count,
        }
        for name, value in counts.items():
            if value is not None:
                require_non_negative(value, name)

    def _require_valid_ratios(self) -> None:
        ratios = {
            "reviewed_pr_ratio": self.reviewed_pr_ratio,
            "bot_pr_ratio": self.bot_pr_ratio,
        }
        for name, value in ratios.items():
            if value is not None:
                require_unit_interval(value, name)

    def _require_valid_draw_position(self) -> None:
        if self.draw_position is not None and self.draw_position < 1:
            raise ContractViolation(f"draw_position must be at least 1, got {self.draw_position}")
