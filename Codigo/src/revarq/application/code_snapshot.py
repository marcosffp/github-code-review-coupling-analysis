"""Código de um commit: checkout, arquivos rastreados e módulos de produção."""

from dataclasses import dataclass
from pathlib import Path

from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.models.repo_id import RepoId
from revarq.domain.models.sha import Sha
from revarq.domain.rules.production_files import ProductionFileClassifier
from revarq.domain.rules.production_layout import production_layout
from revarq.ports.module_layout_detector import ModuleLayoutDetector
from revarq.ports.repository_checkout import RepositoryCheckout

__all__ = ["CodeSnapshot", "take_snapshot"]


@dataclass(frozen=True, slots=True)
class CodeSnapshot:
    """Pasta do checkout, arquivos rastreados e layout já podado para produção."""

    root: Path
    files: tuple[str, ...]
    layout: ModuleLayout


def take_snapshot(
    checkout: RepositoryCheckout,
    detector: ModuleLayoutDetector,
    classifier: ProductionFileClassifier,
    repo: RepoId,
    sha: Sha,
) -> CodeSnapshot:
    """Faz o checkout, lista os arquivos, detecta os módulos e poda os sem produção."""
    root = checkout.checkout(repo, sha)
    files = checkout.tracked_files(root)
    detected = detector.detect(root, files)
    return CodeSnapshot(root, files, production_layout(detected, files, classifier))
