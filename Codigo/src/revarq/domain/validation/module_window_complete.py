"""Regra: ``modulo_janela`` tem uma linha por módulo do layout e por janela com snapshot."""

from collections import defaultdict
from typing import Final

from revarq.domain.models.repo_id import RepoId
from revarq.domain.validation.contract_dataset import ContractDataset
from revarq.domain.validation.violation import Violation

__all__ = ["ModuleWindowComplete"]

_FILE: Final = "modulo_janela.csv"


class ModuleWindowComplete:
    """A tabela do RQ4 cobre exatamente os módulos e as janelas medidos.

    Para cada repositório com dados de snapshot, as janelas são as de ``snapshot_modulos`` (o
    snapshot extraído grava uma linha por módulo do layout) e os módulos são os de ``modulos``.
    Falta uma linha de ``modulo_janela`` para cada par módulo e janela sem ela, e sobra a linha
    de um par que não é módulo do layout ou cuja janela não tem snapshot extraído. Uma violação
    por par, com a chave do repositório.
    """

    code = "module_window_complete"

    def check(self, dataset: ContractDataset) -> list[Violation]:
        windows = _grouped_windows(dataset)
        layout = _grouped_modules(dataset)
        present = _grouped_rows(dataset)
        found: list[Violation] = []
        for repo in sorted(set(windows) | set(present), key=lambda repo: repo.value):
            expected = {(m, w) for w in windows.get(repo, set()) for m in layout.get(repo, set())}
            actual = present.get(repo, set())
            found.extend(self._violations(repo, "missing", sorted(expected - actual)))
            found.extend(self._violations(repo, "unexpected", sorted(actual - expected)))
        return found

    def _violations(self, repo: RepoId, kind: str, pairs: list[tuple[str, int]]) -> list[Violation]:
        return [
            Violation(self.code, _FILE, repo.value, _message(kind, module, window))
            for module, window in sorted(pairs, key=lambda pair: (pair[1], pair[0]))
        ]


def _message(kind: str, module: str, window: int) -> str:
    if kind == "missing":
        return f"W{window} module {module}: no modulo_janela row"
    return f"W{window} module {module}: modulo_janela row without a layout module or snapshot"


def _grouped_windows(dataset: ContractDataset) -> dict[RepoId, set[int]]:
    grouped: defaultdict[RepoId, set[int]] = defaultdict(set)
    for count in dataset.snapshot_modules:
        grouped[count.repo_id].add(count.window)
    return grouped


def _grouped_modules(dataset: ContractDataset) -> dict[RepoId, set[str]]:
    grouped: defaultdict[RepoId, set[str]] = defaultdict(set)
    for module in dataset.modules:
        grouped[module.repo_id].add(module.module)
    return grouped


def _grouped_rows(dataset: ContractDataset) -> dict[RepoId, set[tuple[str, int]]]:
    grouped: defaultdict[RepoId, set[tuple[str, int]]] = defaultdict(set)
    for row in dataset.module_windows:
        grouped[row.repo_id].add((row.module, row.window))
    return grouped
