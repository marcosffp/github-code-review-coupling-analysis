"""Regra do protocolo 7.8: um snapshot por janela da grade e por repositório do roster."""

from collections import defaultdict
from collections.abc import Sequence

from revarq.domain.models.commit_point import CommitPoint
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.models.snapshot_record import SnapshotRecord
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["SnapshotsCoverTheGrid"]

_FILE = "snapshots.csv"


class SnapshotsCoverTheGrid:
    """Cobertura e coerência dos snapshots.

    Com a grade configurada e ao menos uma linha de snapshot (a etapa já rodou), cada repositório
    aceito do roster precisa ter exatamente uma linha por janela, com ``data_fim`` igual ao fim da
    janela. Sem grade ou sem nenhuma linha, a cobertura não é exigida. Em qualquer caso, por
    repositório: as datas de commit não podem recuar de uma janela para a seguinte, um mesmo SHA só
    pode se repetir em janelas seguidas (repositório parado) e, depois de um commit, a janela não
    pode voltar a ficar vazia.
    """

    code = "snapshots_cover_the_grid"

    def __init__(self, grid: FixedWindowGrid | None = None) -> None:
        self._grid = grid

    def check(self, dataset: ContractDataset) -> list[Violation]:
        by_repo = _group(dataset.snapshots)
        violations: list[Violation] = []
        if self._grid is not None and dataset.snapshots:
            for repo in sorted(_roster(dataset), key=lambda item: item.value):
                violations.extend(self._coverage(repo, by_repo.get(repo, [])))
        for repo in sorted(by_repo, key=lambda item: item.value):
            violations.extend(self._coherence(repo, by_repo[repo]))
        return violations

    def _coverage(self, repo: RepoId, rows: Sequence[SnapshotRecord]) -> list[Violation]:
        grid = self._grid
        if grid is None:
            return []
        violations: list[Violation] = []
        present = {row.window: row for row in rows}
        for window in grid.windows():
            row = present.get(window)
            if row is None:
                violations.append(self._violation(repo, window, "snapshot is missing"))
            elif row.window_end != grid.snapshot_moment(window):
                message = "data_fim differs from the end of the window"
                violations.append(self._violation(repo, window, message))
        extra = sorted(window for window in present if window not in grid.windows())
        violations.extend(
            self._violation(repo, window, "window is beyond the grid") for window in extra
        )
        return violations

    def _coherence(self, repo: RepoId, rows: Sequence[SnapshotRecord]) -> list[Violation]:
        violations: list[Violation] = []
        last: CommitPoint | None = None
        seen: dict[Sha, int] = {}
        for row in rows:
            commit = row.commit
            for problem in _problems(commit, last, seen):
                violations.append(self._violation(repo, row.window, problem))
            if commit is not None:
                seen[commit.sha] = row.window
                last = commit
        return violations

    def _violation(self, repo: RepoId, window: int, message: str) -> Violation:
        return Violation(self.code, _FILE, f"{repo.value}@W{window:02d}", message)


def _problems(
    commit: CommitPoint | None, last: CommitPoint | None, seen: dict[Sha, int]
) -> list[str]:
    if commit is None:
        return ["window is empty after an earlier window had a commit"] if last else []
    problems: list[str] = []
    if last is not None and commit.committed_at < last.committed_at:
        problems.append("commit date goes back in time")
    earlier = seen.get(commit.sha)
    if earlier is not None and (last is None or last.sha != commit.sha):
        problems.append(f"sha already used in W{earlier:02d} but not in the previous window")
    return problems


def _roster(dataset: ContractDataset) -> set[RepoId]:
    return {record.repo_id for record in dataset.repositories if record.is_accepted}


def _group(snapshots: Sequence[SnapshotRecord]) -> dict[RepoId, list[SnapshotRecord]]:
    grouped: dict[RepoId, list[SnapshotRecord]] = defaultdict(list)
    for row in sorted(snapshots, key=lambda item: item.window):
        grouped[row.repo_id].append(row)
    return grouped
