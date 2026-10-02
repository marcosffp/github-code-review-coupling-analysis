"""Origem dos snapshots das etapas: checkout e detector de módulos por linguagem."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from revarq.application.code_snapshot import CodeSnapshot, take_snapshot
from revarq.application.snapshot_cache import SnapshotCache
from revarq.domain.models.language import Language
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.rules.production_files import production_files_for
from revarq.ports.module_layout_detector import ModuleLayoutDetector
from revarq.ports.repository_checkout import RepositoryCheckout

__all__ = ["SnapshotSource"]


@dataclass(frozen=True, slots=True)
class SnapshotSource:
    """Tira o snapshot de um commit com o detector de módulos da linguagem."""

    checkout: RepositoryCheckout
    detectors: Callable[[Language], ModuleLayoutDetector]

    def take(self, language: Language, repo: RepoId, sha: Sha) -> CodeSnapshot:
        classifier = production_files_for(language)
        detector = self.detectors(language)
        return take_snapshot(self.checkout, detector, classifier, repo, sha)

    def cache_for(self, language: Language) -> SnapshotCache:
        """Cache novo para uma unidade, que reaproveita o snapshot de cada SHA."""
        return SnapshotCache(partial(self.take, language))
