"""Poda do layout de módulos: só contam módulos com ao menos um arquivo de produção."""

from collections.abc import Iterable

from revarq.domain.models.module_layout import ModuleLayout
from revarq.domain.rules.production_files import ProductionFileClassifier

__all__ = ["production_layout"]


def production_layout(
    layout: ModuleLayout,
    files: Iterable[str],
    classifier: ProductionFileClassifier,
) -> ModuleLayout:
    """Remove as raízes cujo módulo não recebe nenhum arquivo de produção."""
    producing = _modules_with_production(layout, files, classifier)
    return ModuleLayout(
        {root: module for root, module in layout.roots.items() if module in producing}
    )


def _modules_with_production(
    layout: ModuleLayout, files: Iterable[str], classifier: ProductionFileClassifier
) -> frozenset[str]:
    production = (path for path in files if classifier.is_production(path))
    modules = (layout.module_of(path) for path in production)
    return frozenset(module for module in modules if module is not None)
