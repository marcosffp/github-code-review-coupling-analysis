"""Regra do protocolo 6.6: a janela fixa de cada PR é a que a grade dá à data de merge."""

from collections.abc import Sequence

from revarq.domain.models.pull_request_record import PullRequestRecord
from revarq.domain.rules.fixed_window_grid import FixedWindowGrid
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["FixedWindowMatchesMergeDate"]

_FILE = "pr_dados.csv"


class FixedWindowMatchesMergeDate:
    """``janela_fixa`` é a janela da grade que contém ``merged_at`` (vazia fora da grade).

    Sem grade configurada (``[study]`` ausente) a regra não confere nada: o piloto não tem
    ``janela_fixa``. Com grade, um PR que não tem nem janela por release nem janela fixa também
    é violação, porque o censo só guarda PRs em pelo menos uma das duas.
    """

    code = "fixed_window_matches_merge_date"

    def __init__(self, grid: FixedWindowGrid | None = None) -> None:
        self._grid = grid

    def check(self, dataset: ContractDataset) -> list[Violation]:
        if self._grid is None:
            return []
        return self._violations(self._grid, dataset.pull_requests)

    def _violations(
        self, grid: FixedWindowGrid, pull_requests: Sequence[PullRequestRecord]
    ) -> list[Violation]:
        violations: list[Violation] = []
        for pr in sorted(pull_requests, key=lambda item: (item.repo_id.value, item.pr_id)):
            expected = grid.window_of(pr.merged_at)
            key = f"{pr.repo_id.value}#{pr.pr_id}"
            if expected != pr.fixed_window:
                message = (
                    f"fixed window is {_label(pr.fixed_window)}, the grid gives {_label(expected)}"
                )
                violations.append(Violation(self.code, _FILE, key, message))
            elif pr.window is None and expected is None:
                message = "pull request is outside both the release windows and the fixed grid"
                violations.append(Violation(self.code, _FILE, key, message))
        return violations


def _label(window: int | None) -> str:
    return "empty" if window is None else f"W{window:02d}"
