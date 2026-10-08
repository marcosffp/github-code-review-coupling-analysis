"""Fakes das portas do último snapshot e do ``modules.json``."""

from collections.abc import Mapping

from revarq.domain.errors import PermanentError
from revarq.domain.models.language import Language
from revarq.domain.models.module_record import ModuleRecord
from revarq.domain.models.module_summary_record import ModuleSummaryRecord
from revarq.domain.models.repo_id import RepoId
from revarq.ports.snapshot_tree import SnapshotTree

__all__ = ["FakeSnapshotTrees", "InMemoryModulesFiles"]


class FakeSnapshotTrees:
    """Entrega a árvore combinada de cada repositório e registra os pedidos."""

    def __init__(self, trees: Mapping[RepoId, SnapshotTree]) -> None:
        self._trees = dict(trees)
        self.asked: list[RepoId] = []

    def last_snapshot(self, repo: RepoId) -> SnapshotTree:
        self.asked.append(repo)
        tree = self._trees.get(repo)
        if tree is None:
            raise PermanentError(f"{repo.value}: no snapshot recorded")
        return tree


class InMemoryModulesFiles:
    """Guarda o último ``modules.json`` pedido de cada repositório."""

    def __init__(self) -> None:
        self.written: dict[RepoId, tuple[Language, tuple[ModuleRecord, ...], ModuleSummaryRecord]]
        self.written = {}

    def write(
        self,
        language: Language,
        modules: tuple[ModuleRecord, ...],
        summary: ModuleSummaryRecord,
    ) -> None:
        self.written[summary.repo_id] = (language, modules, summary)
