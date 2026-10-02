"""Checagem de um repositório na última release: módulos (C11) e extrator (C12)."""

from collections.abc import Callable
from dataclasses import dataclass

from revarq.application.code_snapshot import CodeSnapshot, take_snapshot
from revarq.application.release_lookup import ReleaseLookup
from revarq.application.snapshot_coupling import production_edges
from revarq.domain.criteria.acceptance_thresholds import AcceptanceThresholds
from revarq.domain.errors import PermanentError
from revarq.domain.models.language import Language
from revarq.domain.models.release_record import ReleaseRecord
from revarq.domain.models.repo_id import RepoId
from revarq.domain.rules.production_files import ProductionFileClassifier
from revarq.ports.dependency_extractor import DependencyExtractor
from revarq.ports.module_layout_detector import ModuleLayoutDetector
from revarq.ports.repository_checkout import RepositoryCheckout

__all__ = ["EXTRACTOR_CRITERION", "MODULES_CRITERION", "RepositoryCheck", "check_repository"]

MODULES_CRITERION = "C11"
EXTRACTOR_CRITERION = "C12"


@dataclass(frozen=True, slots=True)
class RepositoryCheck:
    """Resultado de C11 e C12: módulos de produção e o primeiro critério reprovado.

    ``failed`` é ``None`` quando o repositório passa; senão traz o critério (``C11``
    ou ``C12``) e ``reason`` explica a reprovação.
    """

    module_count: int
    failed: str | None
    reason: str | None


def check_repository(  # noqa: PLR0913, PLR0917 - a checagem precisa das portas e dos limiares
    repo: RepoId,
    language: Language,
    releases: ReleaseLookup,
    checkout: RepositoryCheckout,
    detector_for: Callable[[Language], ModuleLayoutDetector],
    extractor_for: Callable[[Language], DependencyExtractor],
    classifier_for: Callable[[Language], ProductionFileClassifier],
    thresholds: AcceptanceThresholds,
) -> RepositoryCheck:
    """Tira o snapshot da última release e confere C11 e depois C12.

    C11 exige ao menos ``min_modules`` módulos de produção. Se reprova, o extrator nem
    roda (só o primeiro critério reprovado conta). Em C12, qualquer ``PermanentError``
    do extrator reprova o critério e o motivo é mantido. Um ``PermanentError`` do checkout
    ou do detector de módulos também reprova C12, pois o repositório não pôde ser analisado;
    nesse caso ``module_count`` é 0.
    """
    classifier = classifier_for(language)
    latest = _latest(releases, repo)
    try:
        snapshot = take_snapshot(
            checkout, detector_for(language), classifier, repo, latest.commit_sha
        )
    except PermanentError as error:
        return RepositoryCheck(0, EXTRACTOR_CRITERION, str(error))
    modules = len(snapshot.layout.modules)
    if modules < thresholds.min_modules:
        reason = f"{modules} production modules, need {thresholds.min_modules}"
        return RepositoryCheck(modules, MODULES_CRITERION, reason)
    return _check_extractor(snapshot, extractor_for(language), classifier, modules)


def _latest(releases: ReleaseLookup, repo: RepoId) -> ReleaseRecord:
    """Release de maior índice; ``ReleaseLookup.of`` já as devolve ordenadas."""
    return releases.of(repo)[-1]


def _check_extractor(
    snapshot: CodeSnapshot,
    extractor: DependencyExtractor,
    classifier: ProductionFileClassifier,
    modules: int,
) -> RepositoryCheck:
    """C12: o extrator precisa processar o snapshot sem ``PermanentError``."""
    try:
        production_edges(snapshot, extractor, classifier)
    except PermanentError as error:
        return RepositoryCheck(modules, EXTRACTOR_CRITERION, str(error))
    return RepositoryCheck(modules, None, None)
