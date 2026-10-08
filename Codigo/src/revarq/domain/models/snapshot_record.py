"""Linha de ``snapshots_Pn.csv``: o commit do branch padrão no fim de uma janela fixa."""

from dataclasses import dataclass
from datetime import datetime

from revarq.domain.errors import ContractViolation
from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.invariants import require_non_blank
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.timestamps import require_aware

__all__ = ["SnapshotRecord"]


@dataclass(frozen=True, slots=True)
class SnapshotRecord:
    """Snapshot de código de uma janela.

    ``sha`` vazio (``None``) significa que o repositório ainda não tinha commit no fim da janela
    (repositório mais novo que ela); então ``committed_at`` também é vazio e ``reason`` explica.
    Com ``sha``, ``committed_at`` é a data do commit e nunca passa do fim da janela.
    """

    repo_id: RepoId
    window: int
    window_end: datetime
    sha: Sha | None
    committed_at: datetime | None
    reason: str | None

    def __post_init__(self) -> None:
        if isinstance(self.window, bool) or self.window < 1:
            raise ContractViolation(f"snapshot window must be >= 1, got {self.window}")
        require_aware(self.window_end, "window_end")
        if self.sha is None:
            self._require_empty_snapshot()
        else:
            self._require_commit_within_window()

    @property
    def commit(self) -> CommitPoint | None:
        """O commit do snapshot, ou ``None`` se a janela não tem commit."""
        if self.sha is None or self.committed_at is None:
            return None
        return CommitPoint(self.sha, self.committed_at)

    def _require_empty_snapshot(self) -> None:
        if self.committed_at is not None:
            raise ContractViolation(f"{self._label}: committed_at requires a sha")
        if self.reason is None:
            raise ContractViolation(f"{self._label}: an empty sha needs a reason")
        require_non_blank(self.reason, "reason")

    def _require_commit_within_window(self) -> None:
        if self.committed_at is None:
            raise ContractViolation(f"{self._label}: a sha needs committed_at")
        require_aware(self.committed_at, "committed_at")
        if self.committed_at > self.window_end:
            raise ContractViolation(f"{self._label}: the commit is after the end of the window")
        if self.reason is not None:
            raise ContractViolation(f"{self._label}: a reason only applies to an empty sha")

    @property
    def _label(self) -> str:
        return f"{self.repo_id.value}@W{self.window}"
