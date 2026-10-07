"""Opções comuns a todas as etapas do pipeline."""

from dataclasses import dataclass

from revarq.application.skip_policy import SkipCompletedUnits, SkipNothing, SkipPolicy
from revarq.domain.models.invariants import require_jobs
from revarq.domain.models.repo_id import RepoId
from revarq.ports.progress_store import ProgressStore

__all__ = ["StageOptions"]


@dataclass(frozen=True, slots=True)
class StageOptions:
    """Seleção de repositórios (``only``), refazer concluídas (``force``) e threads (``jobs``)."""

    only: frozenset[RepoId] = frozenset()
    force: bool = False
    jobs: int = 1

    def __post_init__(self) -> None:
        require_jobs(self.jobs, "jobs")

    def selects(self, repo: RepoId) -> bool:
        """Verdadeiro se ``only`` está vazio ou contém o repositório."""
        return not self.only or repo in self.only

    def skip_policy(self, progress: ProgressStore) -> SkipPolicy:
        """``SkipNothing`` com ``force``; senão retoma pulando unidades concluídas."""
        if self.force:
            return SkipNothing()
        return SkipCompletedUnits(progress)
