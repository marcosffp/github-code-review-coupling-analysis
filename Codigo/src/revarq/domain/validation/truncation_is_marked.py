"""Regra: nenhum PR com arquivos ou commits faltando fica sem a marca ``truncado`` (G7)."""

from collections import Counter

from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["TruncationIsMarked"]

_FILE = "pr_dados.csv"

type _PullRequestKey = tuple[RepoId, int]


class TruncationIsMarked:
    """Compara os totais que o GitHub informou (``arquivos_alterados_total``, ``n_commits``) com
    as linhas gravadas. Falta de linhas com ``truncado = 0`` é um PR incompleto sem marcação.
    Total vazio (a fonte não informou) não prova truncamento."""

    code = "truncated_pull_request_unmarked"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        files: Counter[_PullRequestKey] = Counter((r.repo_id, r.pr_id) for r in dataset.files)
        commits: Counter[_PullRequestKey] = Counter((r.repo_id, r.pr_id) for r in dataset.commits)
        violations = []
        for pr in sorted(dataset.pull_requests, key=lambda pr: (pr.repo_id.value, pr.pr_id)):
            key = (pr.repo_id, pr.pr_id)
            missing = _missing(pr, files[key], commits[key])
            if not pr.truncated and missing:
                violations.append(
                    Violation(
                        self.code,
                        _FILE,
                        f"{pr.repo_id.value}#{pr.pr_id}",
                        f"{'; '.join(missing)}, but the pull request is not marked truncado",
                    )
                )
        return violations


def _missing(pr: PullRequestRecord, file_rows: int, commit_rows: int) -> list[str]:
    missing = []
    if pr.total_changed_files is not None and pr.total_changed_files > file_rows:
        missing.append(f"{pr.total_changed_files} changed files but {file_rows} file row(s)")
    if pr.commit_count is not None and pr.commit_count > commit_rows:
        missing.append(f"{pr.commit_count} commits but {commit_rows} commit row(s)")
    return missing
