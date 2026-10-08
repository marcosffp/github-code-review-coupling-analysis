"""Regra: toda linha de detalhe (arquivo, review, comentário, commit) tem o seu PR em pr_dados."""

from collections import Counter
from collections.abc import Iterable
from typing import Protocol

from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["ChildRowsHavePullRequest"]


class _Child(Protocol):
    @property
    def repo_id(self) -> RepoId: ...

    @property
    def pr_id(self) -> int: ...


class ChildRowsHavePullRequest:
    """Uma linha de detalhe sem a linha do PR é lixo de uma gravação interrompida (no CSV) ou
    de uma coleta antiga; o PR é refeito na retomada."""

    code = "child_row_without_pull_request"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        stored = {(pr.repo_id, pr.pr_id) for pr in dataset.pull_requests}
        tables: tuple[tuple[str, Iterable[_Child]], ...] = (
            ("pr_arquivos.csv", dataset.files),
            ("reviews.csv", dataset.reviews),
            ("comentarios_inline.csv", dataset.inline_comments),
            ("comentarios_conversa.csv", dataset.conversation_comments),
            ("commits_pr.csv", dataset.commits),
        )
        return [
            violation
            for file_name, rows in tables
            for violation in self._orphans(file_name, rows, stored)
        ]

    def _orphans(
        self, file_name: str, rows: Iterable[_Child], stored: set[tuple[RepoId, int]]
    ) -> list[Violation]:
        orphans = Counter(
            (row.repo_id, row.pr_id) for row in rows if (row.repo_id, row.pr_id) not in stored
        )
        ordered = sorted(orphans.items(), key=lambda item: (item[0][0].value, item[0][1]))
        return [
            Violation(
                self.code,
                file_name,
                f"{repo_id.value}#{pr_id}",
                f"pull request is not in pr_dados ({count} row(s))",
            )
            for (repo_id, pr_id), count in ordered
        ]
