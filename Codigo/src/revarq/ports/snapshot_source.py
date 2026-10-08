"""Porta do commit do branch padrão numa data (o snapshot de código de uma janela)."""

from datetime import datetime
from typing import Protocol

from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.repo_id import RepoId

__all__ = ["WindowCommitSource"]


class WindowCommitSource(Protocol):
    def last_commit_until(self, repo: RepoId, moment: datetime) -> CommitPoint | None:
        """O último commit do branch padrão com data de commit ``<= moment``.

        É o primeiro commit, na ordem do ``git log``, alcançável a partir da ponta do branch
        padrão cuja data de commit não passa de ``moment``. Devolve ``None`` se o repositório
        não tinha nenhum commit até ``moment``.
        """
        ...
