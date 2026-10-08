"""Regra: ``arquivos_alterados`` do PR é o número de linhas de arquivo gravadas."""

from collections import Counter

from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["FileCountMatchesRows"]

_FILE = "pr_dados.csv"

type _PullRequestKey = tuple[RepoId, int]


class FileCountMatchesRows:
    code = "file_count_matches_rows"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        stored: Counter[_PullRequestKey] = Counter(
            (row.repo_id, row.pr_id) for row in dataset.files
        )
        return [
            Violation(
                self.code,
                _FILE,
                f"{pr.repo_id.value}#{pr.pr_id}",
                f"arquivos_alterados is {pr.changed_files} but "
                f"{stored[(pr.repo_id, pr.pr_id)]} file row(s) are stored",
            )
            for pr in sorted(dataset.pull_requests, key=lambda pr: (pr.repo_id.value, pr.pr_id))
            if stored[(pr.repo_id, pr.pr_id)] != pr.changed_files
        ]
